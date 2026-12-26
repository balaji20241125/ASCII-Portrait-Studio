"""ASCII portrait conversion route."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings, get_settings
from app.core.rate_limit import get_client_ip, rate_limiter
from app.models.schemas import ConvertResponse, DetailLevel, RampPreset
from app.services.image_processor import (
    ConversionOptions,
    FileTooLargeError,
    ImageProcessingError,
    ImageProcessorService,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["conversion"])


@router.post(
    "/convert",
    response_model=ConvertResponse,
    summary="Convert Portrait Image to ASCII Art and PNG",
)
async def convert_image(
    request: Request,
    file: UploadFile = File(..., description="Portrait image file (JPG, PNG, or WEBP)."),
    width: Optional[int] = Form(default=None, description="ASCII width in characters (20-240)."),
    brightness: float = Form(default=1.0, description="Brightness multiplier (0.2-2.5)."),
    contrast: float = Form(default=1.0, description="Contrast multiplier (0.2-2.5)."),
    sharpness: float = Form(default=1.2, description="Sharpness multiplier (0.0-3.0)."),
    detail_level: DetailLevel = Form(default="medium", description="Detail preset: low, medium, high, ultra."),
    ramp: RampPreset = Form(default="detailed", description="Density ramp preset: standard, detailed, blocks, minimal."),
    custom_ramp: Optional[str] = Form(default=None, description="Optional custom dark-to-light character ramp (2-128 chars)."),
    invert: bool = Form(default=False, description="Invert luminance mapping polarity."),
    font_size: Optional[int] = Form(default=None, description="Monospace font size in pixels for PNG output (6-28)."),
    line_spacing: float = Form(default=1.0, description="Line height multiplier (0.8-2.0)."),
    letter_spacing: int = Form(default=0, description="Extra horizontal spacing between characters in pixels (0-12)."),
    padding: int = Form(default=24, description="Outer canvas padding in pixels (0-120)."),
    background_color: str = Form(default="#0b1120", description="PNG background hex color."),
    foreground_color: str = Form(default="#e2e8f0", description="PNG foreground hex color."),
    char_aspect_ratio: Optional[float] = Form(default=None, description="Override monospace cell width/height ratio (0.3-1.0)."),
    settings: Settings = Depends(get_settings),
) -> ConvertResponse:
    """Convert an uploaded portrait into ASCII text and a high-resolution PNG."""
    allowed, retry_after = rate_limiter.check(
        scope="convert",
        client_key=get_client_ip(request, settings),
        limit=settings.convert_rate_limit_per_minute,
        window_seconds=60,
    )
    if not allowed:
        await file.close()
        raise HTTPException(
            status_code=429,
            detail={
                "code": "rate_limited",
                "message": "Too many conversion requests. Please wait a moment and try again.",
            },
            headers={"Retry-After": str(retry_after)},
        )

    service = ImageProcessorService(settings=settings)
    max_bytes = settings.max_upload_size_bytes

    try:
        # Read incrementally up to max_bytes + 1 so oversized uploads fail without loading full payload.
        image_bytes = await file.read(max_bytes + 1)
        if len(image_bytes) > max_bytes:
            raise FileTooLargeError(
                f"Uploaded file exceeds the {settings.max_upload_size_mb} MB limit."
            )

        options = ConversionOptions(
            width=width if width is not None else settings.default_ascii_width,
            brightness=brightness,
            contrast=contrast,
            sharpness=sharpness,
            detail_level=detail_level,
            ramp=ramp,
            custom_ramp=custom_ramp,
            invert=invert,
            font_size=font_size if font_size is not None else settings.default_font_size,
            line_spacing=line_spacing,
            letter_spacing=letter_spacing,
            padding=padding,
            background_color=background_color,
            foreground_color=foreground_color,
            char_aspect_ratio=char_aspect_ratio,
        )

        # Offload CPU-bound Pillow/NumPy work from the async event loop.
        return await run_in_threadpool(
            service.convert_image,
            image_bytes,
            file.filename,
            options,
        )
    except ImageProcessingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.error_code, "message": exc.message},
        ) from exc
    except Exception as exc:
        logger.exception("Unexpected error during ASCII portrait conversion")
        raise HTTPException(
            status_code=500,
            detail={
                "code": "internal_error",
                "message": "An unexpected error occurred while processing the image.",
            },
        ) from exc
    finally:
        await file.close()
