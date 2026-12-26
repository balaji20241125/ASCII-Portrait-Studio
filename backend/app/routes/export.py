"""Export route for rendering high-resolution ASCII portrait PNG files."""

import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.rate_limit import get_client_ip, rate_limiter
from app.models.schemas import ExportPngRequest
from app.services.image_processor import ImageProcessingError, ImageProcessorService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/export", tags=["export"])

_UNSAFE_FILENAME_RE = re.compile(r'[^a-zA-Z0-9._-]+')


def _sanitize_download_filename(raw: str | None, fallback: str = "ascii-portrait.png") -> str:
    """Return a safe Content-Disposition filename ending in .png."""
    if not raw:
        return fallback
    cleaned = raw.strip()
    if cleaned.lower().endswith(".png"):
        cleaned = cleaned[:-4]
    cleaned = _UNSAFE_FILENAME_RE.sub("-", cleaned).strip(".-_")
    if not cleaned:
        return fallback
    return f"{cleaned[:100]}.png"


@router.post(
    "/png",
    summary="Export Generated ASCII Art as Scaled High-Resolution PNG",
    response_class=Response,
)
async def export_ascii_png(
    payload: ExportPngRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    """Render an already-generated ASCII portrait string at 1x, 2x, or 3x scale."""
    allowed, retry_after = rate_limiter.check(
        scope="export_png",
        client_key=get_client_ip(request, settings),
        limit=settings.export_rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "rate_limited",
                "message": "Too many export requests. Please wait a moment and try again.",
            },
            headers={"Retry-After": str(retry_after)},
        )

    service = ImageProcessorService(settings=settings)
    download_name = _sanitize_download_filename(payload.filename)

    try:
        png_bytes, png_width, png_height, font_name = await run_in_threadpool(
            service.render_ascii_export_png,
            payload.ascii_art,
            scale=payload.scale,
            font_size=payload.font_size,
            line_spacing=payload.line_spacing,
            letter_spacing=payload.letter_spacing,
            padding=payload.padding,
            background_color=payload.background_color,
            foreground_color=payload.foreground_color,
        )
        return Response(
            content=png_bytes,
            media_type="image/png",
            headers={
                "Content-Disposition": f'attachment; filename="{download_name}"',
                "X-Export-Width": str(png_width),
                "X-Export-Height": str(png_height),
                "X-Export-Font": font_name,
            },
        )
    except ImageProcessingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.error_code, "message": exc.message},
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during high-resolution PNG export")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "internal_error",
                "message": "An unexpected error occurred while exporting the PNG.",
            },
        ) from exc
