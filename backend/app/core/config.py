"""Application settings loaded from environment variables."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# Load backend/.env if present without overriding real environment variables.
_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
if _ENV_FILE.exists():
    load_dotenv(dotenv_path=_ENV_FILE)


class Settings:
    """Centralized configuration for the FastAPI application."""

    def __init__(self) -> None:
        self.app_name: str = os.getenv("APP_NAME", "ASCII Portrait Generator API")
        self.app_version: str = os.getenv("APP_VERSION", "0.1.0")
        self.environment: str = os.getenv("ENVIRONMENT", "development")
        self.host: str = os.getenv("HOST", "127.0.0.1")
        self.port: int = int(os.getenv("PORT", "8000"))
        self.max_upload_size_mb: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "10"))
        self.max_image_pixels: int = int(os.getenv("MAX_IMAGE_PIXELS", "25000000"))
        self.default_ascii_width: int = int(os.getenv("DEFAULT_ASCII_WIDTH", "120"))
        self.min_ascii_width: int = int(os.getenv("MIN_ASCII_WIDTH", "20"))
        self.max_ascii_width: int = int(os.getenv("MAX_ASCII_WIDTH", "240"))
        self.max_ascii_height: int = int(os.getenv("MAX_ASCII_HEIGHT", "220"))
        self.min_font_size: int = int(os.getenv("MIN_FONT_SIZE", "6"))
        self.max_font_size: int = int(os.getenv("MAX_FONT_SIZE", "28"))
        self.default_font_size: int = int(os.getenv("DEFAULT_FONT_SIZE", "14"))
        self.max_output_png_pixels: int = int(
            os.getenv("MAX_OUTPUT_PNG_PIXELS", "24000000")
        )
        self.max_export_png_pixels: int = int(
            os.getenv("MAX_EXPORT_PNG_PIXELS", "32000000")
        )

        # Supabase cloud storage & sharing settings (backend-only secrets)
        # Preferred: new non-JWT secret key (`sb_secret_...`) in SUPABASE_SECRET_KEY.
        # Legacy fallback: JWT service_role key in SUPABASE_SERVICE_ROLE_KEY.
        self.supabase_url: str = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        self.supabase_secret_key: str = os.getenv("SUPABASE_SECRET_KEY", "").strip()
        self.supabase_service_role_key: str = os.getenv(
            "SUPABASE_SERVICE_ROLE_KEY", ""
        ).strip()
        self.supabase_storage_bucket: str = (
            os.getenv("SUPABASE_STORAGE_BUCKET", "ascii-portraits").strip()
            or "ascii-portraits"
        )
        self.supabase_shares_table: str = (
            os.getenv("SUPABASE_SHARES_TABLE", "shared_portraits").strip()
            or "shared_portraits"
        )
        self.public_app_url: str = (
            os.getenv("PUBLIC_APP_URL", "http://localhost:5173").strip().rstrip("/")
            or "http://localhost:5173"
        )
        self.max_share_size_mb: int = int(os.getenv("MAX_SHARE_SIZE_MB", "10"))
        self.convert_rate_limit_per_minute: int = int(
            os.getenv("CONVERT_RATE_LIMIT_PER_MINUTE", "30")
        )
        self.export_rate_limit_per_minute: int = int(
            os.getenv("EXPORT_RATE_LIMIT_PER_MINUTE", "20")
        )
        self.share_rate_limit_per_minute: int = int(
            os.getenv("SHARE_RATE_LIMIT_PER_MINUTE", "10")
        )
        self.delete_rate_limit_per_minute: int = int(
            os.getenv("DELETE_RATE_LIMIT_PER_MINUTE", "20")
        )
        self.trust_proxy_headers: bool = os.getenv("TRUST_PROXY_HEADERS", "false").strip().lower() in (
            "1",
            "true",
            "yes",
        )

        raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
        self.cors_origins: List[str] = [
            origin.strip() for origin in raw_origins.split(",") if origin.strip()
        ]

    @property
    def is_production(self) -> bool:
        """True when running in production environment."""
        return self.environment.strip().lower() == "production"

    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum allowed upload payload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def max_share_size_bytes(self) -> int:
        """Maximum allowed shared PNG artwork size in bytes."""
        return self.max_share_size_mb * 1024 * 1024

    @property
    def supabase_api_key(self) -> str:
        """Return active Supabase backend API key (prefers SUPABASE_SECRET_KEY)."""
        return self.supabase_secret_key or self.supabase_service_role_key

    @property
    def supabase_uses_secret_key_format(self) -> bool:
        """True when the active key uses the new non-JWT `sb_secret_...` format."""
        return self.supabase_api_key.startswith("sb_secret_")

    @property
    def supabase_configured(self) -> bool:
        """True when required backend Supabase credentials are present."""
        return bool(self.supabase_url and self.supabase_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
