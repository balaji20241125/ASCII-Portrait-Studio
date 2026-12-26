"""Unit and API tests for Phase 6 secure public sharing backed by Supabase REST."""

from __future__ import annotations

import base64
import io
from typing import Dict, List, Optional

import httpx2
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.main import app
from app.routes.shares import get_share_service
from app.services.share_service import (
    ShareInvalidIdError,
    ShareService,
    hash_delete_token,
    sanitize_display_label,
    validate_share_id,
    verify_delete_token,
)


def _make_png_b64(size: tuple[int, int] = (120, 150), color: tuple[int, int, int] = (15, 25, 40)) -> str:
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _configured_settings() -> Settings:
    cfg = Settings()
    cfg.supabase_url = "https://demo-project.supabase.co"
    cfg.supabase_secret_key = "sb_secret_fake_test_key_for_unit_tests_only"
    cfg.supabase_service_role_key = ""
    cfg.supabase_storage_bucket = "ascii-portraits"
    cfg.supabase_shares_table = "shared_portraits"
    cfg.public_app_url = "http://localhost:5173"
    cfg.max_share_size_mb = 5
    cfg.share_rate_limit_per_minute = 10
    cfg.delete_rate_limit_per_minute = 20
    return cfg


class FakeSupabaseBackend:
    """In-memory MockTransport emulating Supabase Storage and PostgREST."""

    def __init__(
        self,
        *,
        fail_storage_upload: bool = False,
        fail_db_insert: bool = False,
        fail_storage_delete: bool = False,
    ) -> None:
        self.storage: Dict[str, bytes] = {}
        self.rows: Dict[str, dict] = {}
        self.fail_storage_upload = fail_storage_upload
        self.fail_db_insert = fail_db_insert
        self.fail_storage_delete = fail_storage_delete
        self.deleted_storage_paths: List[str] = []
        self.captured_headers: List[Dict[str, str]] = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        method = request.method.upper()
        self.captured_headers.append(
            {k.lower(): v for k, v in request.headers.items()}
        )

        # Storage upload: POST /storage/v1/object/{bucket}/{object_path}
        if method == "POST" and path.startswith("/storage/v1/object/ascii-portraits/"):
            if self.fail_storage_upload:
                return httpx2.Response(500, json={"message": "storage down"})
            obj_path = path.split("/storage/v1/object/ascii-portraits/", 1)[1]
            self.storage[obj_path] = request.content
            return httpx2.Response(200, json={"Key": f"ascii-portraits/{obj_path}"})

        # Storage delete: DELETE /storage/v1/object/{bucket}
        if method == "DELETE" and path == "/storage/v1/object/ascii-portraits":
            if self.fail_storage_delete:
                return httpx2.Response(500, json={"message": "cleanup failed"})
            import json
            payload = json.loads(request.content.decode("utf-8"))
            for prefix in payload.get("prefixes", []):
                self.storage.pop(prefix, None)
                self.deleted_storage_paths.append(prefix)
            return httpx2.Response(200, json=[])

        # PostgREST insert: POST /rest/v1/shared_portraits
        if method == "POST" and path == "/rest/v1/shared_portraits":
            if self.fail_db_insert:
                return httpx2.Response(500, json={"message": "db write failed"})
            import json
            row = json.loads(request.content.decode("utf-8"))
            self.rows[row["share_id"]] = row
            return httpx2.Response(201)

        # PostgREST fetch: GET /rest/v1/shared_portraits?share_id=eq.{id}
        if method == "GET" and path == "/rest/v1/shared_portraits":
            raw_filter = request.url.params.get("share_id", "")
            target_id = raw_filter.removeprefix("eq.")
            row = self.rows.get(target_id)
            if not row:
                return httpx2.Response(200, json=[])
            select_str = request.url.params.get("select", "")
            if select_str:
                cols = [c.strip() for c in select_str.split(",") if c.strip()]
                projected = {k: row.get(k) for k in cols}
                return httpx2.Response(200, json=[projected])
            return httpx2.Response(200, json=[row])

        # PostgREST delete: DELETE /rest/v1/shared_portraits?share_id=eq.{id}
        if method == "DELETE" and path == "/rest/v1/shared_portraits":
            raw_filter = request.url.params.get("share_id", "")
            target_id = raw_filter.removeprefix("eq.")
            self.rows.pop(target_id, None)
            return httpx2.Response(204)

        return httpx2.Response(404, json={"message": f"Unhandled {method} {path}"})


def _make_client_with_fake(
    fake: FakeSupabaseBackend,
    settings: Optional[Settings] = None,
) -> TestClient:
    cfg = settings or _configured_settings()
    http_client = httpx2.Client(transport=httpx2.MockTransport(fake.handler))
    service = ShareService(settings=cfg, http_client=http_client)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_share_service] = lambda: service
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clean_state():
    rate_limiter.reset()
    yield
    rate_limiter.reset()
    app.dependency_overrides.clear()


def test_share_status_unconfigured_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    cfg = Settings()
    cfg.supabase_url = ""
    cfg.supabase_secret_key = ""
    cfg.supabase_service_role_key = ""
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_share_service] = lambda: ShareService(settings=cfg)
    client = TestClient(app)
    res = client.get("/api/shares/status")
    assert res.status_code == 200
    assert res.json()["configured"] is False

    create_res = client.post("/api/shares", json={"image_base64": _make_png_b64()})
    assert create_res.status_code == 503
    assert create_res.json()["detail"]["code"] == "storage_not_configured"


def test_sb_secret_key_uses_apikey_only_without_bearer() -> None:
    fake = FakeSupabaseBackend()
    cfg = _configured_settings()
    cfg.supabase_secret_key = "sb_secret_unit_test_dummy_value"
    cfg.supabase_service_role_key = "legacy_should_be_ignored_when_secret_set"
    client = _make_client_with_fake(fake, settings=cfg)

    create_res = client.post("/api/shares", json={"image_base64": _make_png_b64()})
    assert create_res.status_code == 201
    share = create_res.json()

    assert client.get(f"/api/shares/{share['share_id']}").status_code == 200
    assert (
        client.delete(
            f"/api/shares/{share['share_id']}",
            headers={"X-Delete-Token": share["delete_token"]},
        ).status_code
        == 200
    )

    assert len(fake.captured_headers) >= 4
    for hdrs in fake.captured_headers:
        assert hdrs.get("apikey") == "sb_secret_unit_test_dummy_value"
        assert "authorization" not in hdrs


def test_legacy_service_role_jwt_keeps_bearer_compat() -> None:
    fake = FakeSupabaseBackend()
    cfg = _configured_settings()
    cfg.supabase_secret_key = ""
    cfg.supabase_service_role_key = "legacy.jwt.dummy_value"
    client = _make_client_with_fake(fake, settings=cfg)

    create_res = client.post("/api/shares", json={"image_base64": _make_png_b64()})
    assert create_res.status_code == 201
    assert len(fake.captured_headers) >= 2
    for hdrs in fake.captured_headers:
        assert hdrs.get("apikey") == "legacy.jwt.dummy_value"
        assert hdrs.get("authorization") == "Bearer legacy.jwt.dummy_value"


def test_sb_secret_placed_in_legacy_var_still_omits_bearer() -> None:
    fake = FakeSupabaseBackend()
    cfg = _configured_settings()
    cfg.supabase_secret_key = ""
    cfg.supabase_service_role_key = "sb_secret_placed_in_legacy_env"
    client = _make_client_with_fake(fake, settings=cfg)

    assert client.post("/api/shares", json={"image_base64": _make_png_b64()}).status_code == 201
    for hdrs in fake.captured_headers:
        assert hdrs.get("apikey") == "sb_secret_placed_in_legacy_env"
        assert "authorization" not in hdrs


def test_create_retrieve_and_delete_share_flow() -> None:
    fake = FakeSupabaseBackend()
    client = _make_client_with_fake(fake)

    png_b64 = _make_png_b64()
    res1 = client.post(
        "/api/shares",
        json={
            "image_base64": png_b64,
            "ascii_art": "@#@\n#@#",
            "original_filename": "../../secret/My Portrait.png",
            "title": "Studio Portrait",
            "metadata": {"ascii_width": 60, "ramp_name": "standard", "evil_key": "ignored"},
        },
    )
    res2 = client.post("/api/shares", json={"image_base64": png_b64})

    assert res1.status_code == 201
    assert res2.status_code == 201
    s1 = res1.json()
    s2 = res2.json()

    # Unpredictable unique IDs and tokens
    assert s1["share_id"] != s2["share_id"]
    assert s1["delete_token"] != s2["delete_token"]
    assert s1["share_path"] == f"/share/{s1['share_id']}"

    # Server controls storage path (never derived from user filename)
    stored_row = fake.rows[s1["share_id"]]
    assert stored_row["storage_path"] == f"shares/{s1['share_id']}.png"
    assert stored_row["original_filename"] == "My Portrait.png"
    assert "evil_key" not in stored_row["metadata"]

    # Plaintext deletion token is NEVER stored — only SHA-256 hash
    assert stored_row["delete_token_hash"] == hash_delete_token(s1["delete_token"])
    assert stored_row["delete_token_hash"] != s1["delete_token"]

    # Public GET never leaks delete_token or delete_token_hash
    get_res = client.get(f"/api/shares/{s1['share_id']}")
    assert get_res.status_code == 200
    pub = get_res.json()
    assert pub["share_id"] == s1["share_id"]
    assert pub["ascii_art"] == "@#@\n#@#"
    assert "delete_token" not in pub
    assert "delete_token_hash" not in pub

    # Missing token -> 401
    del_missing = client.delete(f"/api/shares/{s1['share_id']}")
    assert del_missing.status_code == 401

    # Wrong token -> 403 and share still exists
    del_wrong = client.delete(
        f"/api/shares/{s1['share_id']}",
        headers={"X-Delete-Token": "wrong-token"},
    )
    assert del_wrong.status_code == 403
    assert s1["share_id"] in fake.rows

    # Valid token -> 200 and cleans up BOTH DB record and storage object
    del_ok = client.delete(
        f"/api/shares/{s1['share_id']}",
        headers={"X-Delete-Token": s1["delete_token"]},
    )
    assert del_ok.status_code == 200
    assert del_ok.json()["storage_cleaned"] is True
    assert s1["share_id"] not in fake.rows
    assert f"shares/{s1['share_id']}.png" not in fake.storage

    # Subsequent GET returns 404
    assert client.get(f"/api/shares/{s1['share_id']}").status_code == 404


def test_storage_failure_and_db_rollback_cleanup() -> None:
    # Storage upload failure returns 502 and leaves DB empty
    upload_fail = FakeSupabaseBackend(fail_storage_upload=True)
    client1 = _make_client_with_fake(upload_fail)
    r1 = client1.post("/api/shares", json={"image_base64": _make_png_b64()})
    assert r1.status_code == 502
    assert len(upload_fail.rows) == 0

    # DB insert failure after upload triggers automatic storage cleanup rollback
    db_fail = FakeSupabaseBackend(fail_db_insert=True)
    client2 = _make_client_with_fake(db_fail)
    r2 = client2.post("/api/shares", json={"image_base64": _make_png_b64()})
    assert r2.status_code == 502
    assert len(db_fail.rows) == 0
    assert len(db_fail.storage) == 0
    assert len(db_fail.deleted_storage_paths) == 1


def test_invalid_ids_path_manipulation_and_bad_images() -> None:
    fake = FakeSupabaseBackend()
    client = _make_client_with_fake(fake)

    with pytest.raises(ShareInvalidIdError):
        validate_share_id("../etc/passwd")
    with pytest.raises(ShareInvalidIdError):
        validate_share_id("short")

    assert client.get("/api/shares/bad!id$here").status_code == 400
    assert client.get("/api/shares/valid_but_missing_id_1234").status_code == 404

    # Non-PNG bytes rejected
    fake_png = base64.b64encode(b"not-a-real-png-payload").decode("ascii")
    r_bad = client.post("/api/shares", json={"image_base64": fake_png})
    assert r_bad.status_code == 400
    assert r_bad.json()["detail"]["code"] == "invalid_png"

    # Oversized PNG rejected (custom 0 MB cap)
    cfg = _configured_settings()
    cfg.max_share_size_mb = 0
    small_client = _make_client_with_fake(fake, settings=cfg)
    r_big = small_client.post("/api/shares", json={"image_base64": _make_png_b64()})
    assert r_big.status_code == 413
    assert r_big.json()["detail"]["code"] == "share_too_large"

    assert sanitize_display_label("C:\\Users\\me\\portrait.png") == "portrait.png"
    token = "my-secret-token"
    assert verify_delete_token(token, hash_delete_token(token)) is True
    assert verify_delete_token("other", hash_delete_token(token)) is False


def test_rate_limiting_returns_429() -> None:
    fake = FakeSupabaseBackend()
    cfg = _configured_settings()
    cfg.share_rate_limit_per_minute = 2
    client = _make_client_with_fake(fake, settings=cfg)

    png_b64 = _make_png_b64()
    assert client.post("/api/shares", json={"image_base64": png_b64}).status_code == 201
    assert client.post("/api/shares", json={"image_base64": png_b64}).status_code == 201
    blocked = client.post("/api/shares", json={"image_base64": png_b64})
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["code"] == "rate_limited"
    assert "retry-after" in blocked.headers
