"""FastAPI application entry point with production security hardening."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.core.config import Settings, get_settings
from app.routes import convert, export, health, shares


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline defensive HTTP security headers to all API responses."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings if settings is not None else get_settings()

    if cfg.is_production and ("*" in cfg.cors_origins or not cfg.cors_origins):
        raise ValueError(
            "Production CORS_ORIGINS must specify explicit allowed frontend domain(s) and must not contain '*'."
        )

    docs_url = None if cfg.is_production else "/docs"
    redoc_url = None if cfg.is_production else "/redoc"
    openapi_url = None if cfg.is_production else "/openapi.json"

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "Backend API for the ASCII Portrait Generator. "
            "Provides portrait-to-ASCII conversion, high-res PNG export, and secure public sharing."
        ),
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "X-Delete-Token"],
        expose_headers=[
            "Content-Disposition",
            "Retry-After",
            "X-Export-Width",
            "X-Export-Height",
            "X-Export-Font",
        ],
    )

    application.include_router(health.router)
    application.include_router(convert.router)
    application.include_router(export.router)
    application.include_router(shares.router)

    return application


app = create_app()
