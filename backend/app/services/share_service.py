"""Secure Supabase Storage and PostgreSQL sharing service.

Uses Supabase's official HTTPS REST APIs directly via httpx2 with backend-only
secret API keys (`sb_secret_...` via SUPABASE_SECRET_KEY, with backward
compatibility for legacy JWT SUPABASE_SERVICE_ROLE_KEY). Never stores original
uploaded photographs.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
import hashlib
import hmac
import io
import logging
from pathlib import Path
import re
import secrets
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote
import warnings

import httpx2
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings, get_settings
from app.models.schemas import (
    PublicShareResponse,
    ShareCreateRequest,
    ShareCreateResponse,
    ShareDeleteResponse,
)

logger = logging.getLogger(__name__)

_SHARE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_ALLOWED_METADATA_KEYS = {
    "ascii_width",
    "ascii_height",
    "ramp_name",
    "ramp_length",
    "detail_level",
    "font_name",
    "font_size",
    "line_spacing",
    "letter_spacing",
    "padding",
    "background_color",
    "foreground_color",
    "inverted",
    "character_count",
}


class ShareServiceError(Exception):
    """Base exception for sharing operations carrying HTTP status and code."""

    status_code: int = 400
    error_code: str = "share_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ShareNotConfiguredError(ShareServiceError):
    status_code = 503
    error_code = "storage_not_configured"


class ShareInvalidIdError(ShareServiceError):
    status_code = 400
    error_code = "invalid_share_id"


class ShareNotFoundError(ShareServiceError):
    status_code = 404
    error_code = "share_not_found"


class ShareUnauthorizedError(ShareServiceError):
    status_code = 401
    error_code = "missing_delete_token"


class ShareForbiddenError(ShareServiceError):
    status_code = 403
    error_code = "invalid_delete_token"


class SharePayloadTooLargeError(ShareServiceError):
    status_code = 413
    error_code = "share_too_large"


class ShareInvalidImageError(ShareServiceError):
    status_code = 400
    error_code = "invalid_png"


class ShareStorageError(ShareServiceError):
    status_code = 502
    error_code = "storage_error"


def validate_share_id(share_id: str) -> str:
    """Strictly validate share_id to prevent path traversal or injection."""
    if not isinstance(share_id, str) or not _SHARE_ID_RE.match(share_id):
        raise ShareInvalidIdError("Invalid share identifier.")
    return share_id


def hash_delete_token(token: str) -> str:
    """Hash a deletion token with SHA-256 so plaintext tokens are never stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_delete_token(provided_token: str, stored_hash: str) -> bool:
    """Constant-time comparison between provided token hash and stored hash."""
    if not provided_token or not stored_hash:
        return False
    candidate_hash = hash_delete_token(provided_token)
    return hmac.compare_digest(candidate_hash, stored_hash)


def sanitize_display_label(value: Optional[str], max_length: int = 120) -> Optional[str]:
    """Strip directory paths and control characters from optional display labels."""
    if not value:
        return None
    base = Path(value.replace("\\", "/")).name
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    if not cleaned:
        return None
    return cleaned[:max_length]


def sanitize_metadata(raw: Optional[dict]) -> Dict[str, Any]:
    """Keep only allow-listed safe scalar portrait metadata fields."""
    if not isinstance(raw, dict):
        return {}
    safe: Dict[str, Any] = {}
    for key in _ALLOWED_METADATA_KEYS:
        if key not in raw:
            continue
        val = raw[key]
        if isinstance(val, (bool, int, float)):
            safe[key] = val
        elif isinstance(val, str):
            safe[key] = val[:64]
    return safe


class ShareService:
    """Manages secure creation, retrieval, and authorized deletion of shared portraits."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        http_client: Optional[httpx2.Client] = None,
    ) -> None:
        self._settings = settings
        self._http_client = http_client

    @property
    def settings(self) -> Settings:
        return self._settings if self._settings is not None else get_settings()

    def _require_configured(self) -> Settings:
        cfg = self.settings
        if not cfg.supabase_configured:
            raise ShareNotConfiguredError(
                "Public sharing is not configured on this server. "
                "Set SUPABASE_URL and SUPABASE_SECRET_KEY in backend/.env."
            )
        if cfg.is_production and not cfg.supabase_url.lower().startswith("https://"):
            raise ShareNotConfiguredError(
                "Production SUPABASE_URL must use HTTPS to protect server credentials."
            )
        return cfg

    def _service_headers(self, cfg: Settings, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Build Supabase authentication headers for the configured key format.

        - New `sb_secret_...` keys are NOT JWTs: send ONLY the `apikey` header
          and omit `Authorization: Bearer` per current Supabase docs.
        - Legacy JWT `service_role` keys send both `apikey` and `Authorization: Bearer`.
        """
        api_key = cfg.supabase_api_key
        headers: Dict[str, str] = {"apikey": api_key}
        if not cfg.supabase_uses_secret_key_format:
            headers["Authorization"] = f"Bearer {api_key}"
        if extra:
            headers.update(extra)
        return headers

    def _build_public_image_url(self, cfg: Settings, storage_path: str) -> str:
        encoded_bucket = quote(cfg.supabase_storage_bucket, safe="")
        encoded_path = quote(storage_path, safe="/")
        return f"{cfg.supabase_url}/storage/v1/object/public/{encoded_bucket}/{encoded_path}"

    def _decode_and_validate_png(self, image_base64: str) -> Tuple[bytes, int, int]:
        """Decode base64 payload and verify it is a valid bounded PNG image."""
        raw_b64 = image_base64.strip()
        if raw_b64.startswith("data:"):
            parts = raw_b64.split(",", 1)
            if len(parts) != 2 or "image/png" not in parts[0].lower():
                raise ShareInvalidImageError("Only generated PNG artwork can be shared.")
            raw_b64 = parts[1]

        max_bytes = self.settings.max_share_size_bytes
        # Guard against huge base64 allocations BEFORE decoding.
        max_b64_len = ((max_bytes * 4) // 3) + 64
        if len(raw_b64) > max_b64_len:
            raise SharePayloadTooLargeError(
                f"Shared PNG exceeds the {self.settings.max_share_size_mb} MB limit."
            )

        try:
            png_bytes = base64.b64decode(raw_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ShareInvalidImageError("Invalid base64 image payload.") from exc

        if not png_bytes:
            raise ShareInvalidImageError("Image payload is empty.")

        if len(png_bytes) > max_bytes:
            raise SharePayloadTooLargeError(
                f"Shared PNG exceeds the {self.settings.max_share_size_mb} MB limit."
            )

        if not png_bytes.startswith(_PNG_SIGNATURE):
            raise ShareInvalidImageError("Only valid PNG artwork can be shared.")

        previous_max_pixels = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = self.settings.max_export_png_pixels
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                raw = Image.open(io.BytesIO(png_bytes))
            with raw as img:
                if (img.format or "").upper() != "PNG":
                    raise ShareInvalidImageError("Uploaded artwork must be a valid PNG image.")
                width, height = img.size
                if width <= 0 or height <= 0:
                    raise ShareInvalidImageError("PNG has invalid dimensions.")
                if width * height > self.settings.max_export_png_pixels:
                    raise SharePayloadTooLargeError(
                        "PNG resolution exceeds safe public sharing pixel limits."
                    )
                img.verify()
                return png_bytes, width, height
        except ShareServiceError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise SharePayloadTooLargeError(
                "PNG resolution exceeds safe public sharing pixel limits."
            ) from exc
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ShareInvalidImageError("Could not verify generated PNG image.") from exc
        finally:
            Image.MAX_IMAGE_PIXELS = previous_max_pixels

    def _upload_storage_object(
        self,
        client: httpx2.Client,
        cfg: Settings,
        storage_path: str,
        png_bytes: bytes,
    ) -> None:
        encoded_bucket = quote(cfg.supabase_storage_bucket, safe="")
        encoded_path = quote(storage_path, safe="/")
        url = f"{cfg.supabase_url}/storage/v1/object/{encoded_bucket}/{encoded_path}"
        response = client.post(
            url,
            content=png_bytes,
            headers=self._service_headers(
                cfg,
                {
                    "Content-Type": "image/png",
                    # Short TTL balances CDN caching with timely removal after creator deletion.
                    "Cache-Control": "300",
                    "x-upsert": "false",
                },
            ),
        )
        if response.status_code not in (200, 201):
            logger.error("Supabase storage upload failed: status=%s", response.status_code)
            raise ShareStorageError("Failed to upload generated artwork to cloud storage.")

    def _delete_storage_object(
        self,
        client: httpx2.Client,
        cfg: Settings,
        storage_path: str,
    ) -> bool:
        encoded_bucket = quote(cfg.supabase_storage_bucket, safe="")
        url = f"{cfg.supabase_url}/storage/v1/object/{encoded_bucket}"
        try:
            response = client.request(
                "DELETE",
                url,
                json={"prefixes": [storage_path]},
                headers=self._service_headers(cfg, {"Content-Type": "application/json"}),
            )
            if response.status_code in (200, 204):
                return True
            logger.warning(
                "Supabase storage cleanup returned status=%s for path=%s",
                response.status_code,
                storage_path,
            )
            return False
        except httpx2.HTTPError as exc:
            logger.warning("Supabase storage cleanup error for path=%s: %s", storage_path, exc)
            return False

    def _get_client(self) -> Tuple[httpx2.Client, bool]:
        if self._http_client is not None:
            return self._http_client, False
        return httpx2.Client(timeout=20.0), True

    def create_share(self, payload: ShareCreateRequest) -> ShareCreateResponse:
        """Validate PNG, upload to Supabase Storage, and persist metadata with rollback."""
        cfg = self._require_configured()
        png_bytes, png_width, png_height = self._decode_and_validate_png(payload.image_base64)

        share_id = secrets.token_urlsafe(16)
        delete_token = secrets.token_urlsafe(32)
        token_hash = hash_delete_token(delete_token)

        # Server-controlled path guarantees zero path traversal from user inputs.
        storage_path = f"shares/{share_id}.png"
        clean_filename = sanitize_display_label(payload.original_filename, max_length=160)
        clean_title = sanitize_display_label(payload.title, max_length=120) or clean_filename
        clean_metadata = sanitize_metadata(payload.metadata)
        clean_ascii = (
            payload.ascii_art.replace("\r\n", "\n").replace("\r", "\n")
            if payload.ascii_art
            else None
        )
        created_at = datetime.now(timezone.utc).isoformat()

        record = {
            "share_id": share_id,
            "storage_path": storage_path,
            "original_filename": clean_filename,
            "title": clean_title,
            "ascii_art": clean_ascii,
            "png_width": png_width,
            "png_height": png_height,
            "file_size_bytes": len(png_bytes),
            "metadata": clean_metadata,
            "delete_token_hash": token_hash,
            "created_at": created_at,
        }

        client, should_close = self._get_client()
        try:
            self._upload_storage_object(client, cfg, storage_path, png_bytes)

            db_url = f"{cfg.supabase_url}/rest/v1/{quote(cfg.supabase_shares_table, safe='')}"
            try:
                db_resp = client.post(
                    db_url,
                    json=record,
                    headers=self._service_headers(
                        cfg,
                        {
                            "Content-Type": "application/json",
                            "Prefer": "return=minimal",
                        },
                    ),
                )
            except httpx2.HTTPError as exc:
                self._delete_storage_object(client, cfg, storage_path)
                raise ShareStorageError("Failed to save share metadata to database.") from exc

            if db_resp.status_code not in (200, 201, 204):
                logger.error("Supabase DB insert failed: status=%s", db_resp.status_code)
                self._delete_storage_object(client, cfg, storage_path)
                raise ShareStorageError("Failed to save share metadata to database.")

            share_path = f"/share/{share_id}"
            return ShareCreateResponse(
                share_id=share_id,
                share_path=share_path,
                share_url=f"{cfg.public_app_url}{share_path}",
                image_url=self._build_public_image_url(cfg, storage_path),
                delete_token=delete_token,
                original_filename=clean_filename,
                title=clean_title,
                png_width=png_width,
                png_height=png_height,
                file_size_bytes=len(png_bytes),
                created_at=created_at,
            )
        except httpx2.HTTPError as exc:
            raise ShareStorageError("Cloud storage service is temporarily unreachable.") from exc
        finally:
            if should_close:
                client.close()

    def _fetch_share_record(
        self,
        client: httpx2.Client,
        cfg: Settings,
        share_id: str,
        select_fields: str,
    ) -> Dict[str, Any]:
        table = quote(cfg.supabase_shares_table, safe="")
        db_url = f"{cfg.supabase_url}/rest/v1/{table}"
        response = client.get(
            db_url,
            params={"share_id": f"eq.{share_id}", "select": select_fields, "limit": "1"},
            headers=self._service_headers(cfg),
        )
        if response.status_code != 200:
            logger.error("Supabase DB fetch failed: status=%s", response.status_code)
            raise ShareStorageError("Failed to retrieve shared portrait.")

        rows = response.json()
        if not rows:
            raise ShareNotFoundError("Shared portrait not found or has been deleted.")
        return rows[0]

    def get_public_share(self, share_id: str) -> PublicShareResponse:
        """Fetch a public shared portrait without exposing deletion secrets."""
        cfg = self._require_configured()
        safe_id = validate_share_id(share_id)

        client, should_close = self._get_client()
        try:
            row = self._fetch_share_record(
                client,
                cfg,
                safe_id,
                select_fields=(
                    "share_id,storage_path,original_filename,title,ascii_art,"
                    "png_width,png_height,file_size_bytes,metadata,created_at"
                ),
            )
            return PublicShareResponse(
                share_id=row["share_id"],
                image_url=self._build_public_image_url(cfg, row["storage_path"]),
                ascii_art=row.get("ascii_art"),
                original_filename=row.get("original_filename"),
                title=row.get("title"),
                png_width=row["png_width"],
                png_height=row["png_height"],
                file_size_bytes=row["file_size_bytes"],
                metadata=row.get("metadata") or {},
                created_at=row["created_at"],
            )
        except httpx2.HTTPError as exc:
            raise ShareStorageError("Cloud storage service is temporarily unreachable.") from exc
        finally:
            if should_close:
                client.close()

    def delete_share(self, share_id: str, delete_token: Optional[str]) -> ShareDeleteResponse:
        """Verify ownership token, delete DB record, and clean up stored PNG object."""
        cfg = self._require_configured()
        safe_id = validate_share_id(share_id)
        if not delete_token or not delete_token.strip():
            raise ShareUnauthorizedError("A valid X-Delete-Token header is required to delete this share.")

        client, should_close = self._get_client()
        try:
            row = self._fetch_share_record(
                client,
                cfg,
                safe_id,
                select_fields="share_id,storage_path,delete_token_hash",
            )
            if not verify_delete_token(delete_token.strip(), row.get("delete_token_hash", "")):
                raise ShareForbiddenError("Invalid deletion token for this shared portrait.")

            table = quote(cfg.supabase_shares_table, safe="")
            db_url = f"{cfg.supabase_url}/rest/v1/{table}"
            del_resp = client.delete(
                db_url,
                params={"share_id": f"eq.{safe_id}"},
                headers=self._service_headers(cfg),
            )
            if del_resp.status_code not in (200, 204):
                logger.error("Supabase DB delete failed: status=%s", del_resp.status_code)
                raise ShareStorageError("Failed to remove shared portrait record.")

            # Clean up stored PNG object after removing the DB record so the share is immediately offline.
            storage_cleaned = self._delete_storage_object(client, cfg, row["storage_path"])
            return ShareDeleteResponse(
                status="deleted",
                share_id=safe_id,
                storage_cleaned=storage_cleaned,
            )
        except httpx2.HTTPError as exc:
            raise ShareStorageError("Cloud storage service is temporarily unreachable.") from exc
        finally:
            if should_close:
                client.close()
