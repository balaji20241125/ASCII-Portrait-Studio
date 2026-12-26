"""Unit tests for the Phase 2 ASCII portrait conversion engine."""

from __future__ import annotations

import base64
import io

import numpy as np
from PIL import Image, ImageDraw
import pytest

from app.core.config import Settings
from app.services.image_processor import (
    CHARACTER_RAMPS,
    ConversionOptions,
    ConversionParameterError,
    EmptyFileError,
    FileTooLargeError,
    ImageProcessorService,
    InvalidImageError,
    OutputLimitExceededError,
    UnsupportedFormatError,
)


def make_synthetic_portrait_bytes(
    size: tuple[int, int] = (400, 500),
    fmt: str = "PNG",
    mode: str = "RGB",
) -> bytes:
    """Create a realistic-contrast synthetic portrait with hair, eyes, nose, and lips."""
    w, h = size
    img = Image.new("RGB", (w, h), (22, 26, 36))
    draw = ImageDraw.Draw(img)

    # Shoulders
    draw.ellipse((int(w * 0.12), int(h * 0.72), int(w * 0.88), int(h * 1.18)), fill=(62, 68, 86))
    # Neck
    draw.rectangle((int(w * 0.40), int(h * 0.62), int(w * 0.60), int(h * 0.78)), fill=(195, 162, 140))
    # Hair halo
    draw.ellipse((int(w * 0.18), int(h * 0.08), int(w * 0.82), int(h * 0.60)), fill=(28, 22, 20))
    # Lit face oval
    draw.ellipse((int(w * 0.24), int(h * 0.16), int(w * 0.76), int(h * 0.70)), fill=(224, 192, 168))
    # Subtle side shading for cheekbones
    draw.ellipse((int(w * 0.26), int(h * 0.34), int(w * 0.38), int(h * 0.56)), fill=(198, 165, 142))
    draw.ellipse((int(w * 0.62), int(h * 0.34), int(w * 0.74), int(h * 0.56)), fill=(198, 165, 142))
    # Eyebrows
    draw.line((int(w * 0.32), int(h * 0.32), int(w * 0.44), int(h * 0.31)), fill=(35, 25, 22), width=max(2, w // 55))
    draw.line((int(w * 0.56), int(h * 0.31), int(w * 0.68), int(h * 0.32)), fill=(35, 25, 22), width=max(2, w // 55))
    # Eyes (sclera + dark pupils + catchlight)
    for cx in (0.38, 0.62):
        ex, ey = int(w * cx), int(h * 0.38)
        rx, ry = int(w * 0.055), int(h * 0.025)
        draw.ellipse((ex - rx, ey - ry, ex + rx, ey + ry), fill=(246, 246, 248), outline=(40, 32, 30))
        pr = max(3, int(w * 0.024))
        draw.ellipse((ex - pr, ey - pr, ex + pr, ey + pr), fill=(18, 16, 20))
        draw.ellipse((ex - 2, ey - pr // 2 - 1, ex + 1, ey - pr // 2 + 2), fill=(255, 255, 255))
    # Nose bridge highlight and shadow tip
    draw.line((int(w * 0.50), int(h * 0.38), int(w * 0.50), int(h * 0.51)), fill=(246, 224, 204), width=max(2, w // 45))
    draw.ellipse((int(w * 0.46), int(h * 0.50), int(w * 0.54), int(h * 0.54)), fill=(162, 128, 108))
    # Lips
    draw.chord((int(w * 0.40), int(h * 0.56), int(w * 0.60), int(h * 0.63)), start=0, end=180, fill=(138, 62, 68))
    draw.line((int(w * 0.40), int(h * 0.595), int(w * 0.60), int(h * 0.595)), fill=(86, 34, 38), width=max(1, h // 150))

    if mode != "RGB":
        img = img.convert(mode)

    buf = io.BytesIO()
    save_kwargs = {"quality": 92} if fmt in ("JPEG", "WEBP") else {}
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


def test_portrait_conversion_quality_and_dimensions() -> None:
    service = ImageProcessorService()
    data = make_synthetic_portrait_bytes((400, 500), fmt="PNG")
    opts = ConversionOptions(width=100, detail_level="high", ramp="detailed", font_size=14)

    result = service.convert_image(data, filename="portrait.png", options=opts)
    meta = result.metadata

    assert result.status == "success"
    assert result.image_format == "png"
    assert result.image_data_url == f"data:image/png;base64,{result.image_base64}"
    assert meta.source_format == "PNG"
    assert meta.source_width == 400
    assert meta.source_height == 500
    assert meta.ascii_width == 100
    assert meta.ascii_height > 0

    lines = result.ascii_art.split("\n")
    assert len(lines) == meta.ascii_height
    assert all(len(line) == meta.ascii_width for line in lines)

    # Rich tonal ramp usage confirms features & shading are preserved rather than flat output.
    unique_chars = set(result.ascii_art.replace("\n", ""))
    assert len(unique_chars) >= 12

    # Facial feature contrast: eye row (dark pupils inside bright face) has mixed characters.
    eye_row_idx = int(meta.ascii_height * 0.38)
    eye_row = lines[eye_row_idx]
    assert len(set(eye_row)) >= 5

    # Verify rendered PNG decodes cleanly, matches metadata, and preserves visual aspect ratio.
    png_bytes = base64.b64decode(result.image_base64)
    with Image.open(io.BytesIO(png_bytes)) as rendered:
        assert rendered.format == "PNG"
        assert rendered.size == (meta.png_width, meta.png_height)

        content_w = meta.png_width - 2 * meta.padding
        content_h = meta.png_height - 2 * meta.padding
        src_ratio = meta.source_width / meta.source_height
        out_ratio = content_w / content_h
        assert abs(out_ratio - src_ratio) / src_ratio < 0.08

        arr = np.asarray(rendered)
        # Corner matches background color (#0b1120 -> 11, 17, 32).
        assert tuple(int(c) for c in arr[0, 0]) == (11, 17, 32)
        # Rendered canvas has strong contrast between background and foreground glyphs.
        assert float(arr.std()) > 10.0


def test_exif_orientation_correction() -> None:
    service = ImageProcessorService()
    # Create a landscape 300x150 image tagged EXIF Orientation=6 (rotated 90° CW -> 150x300 portrait).
    img = Image.new("RGB", (300, 150), (20, 20, 20))
    draw = ImageDraw.Draw(img)
    draw.rectangle((10, 10, 120, 140), fill=(240, 240, 240))
    exif = img.getexif()
    exif[274] = 6

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif, quality=92)

    result = service.convert_image(buf.getvalue(), filename="rotated.jpg")
    assert result.metadata.exif_orientation_applied is True
    assert result.metadata.source_width == 150
    assert result.metadata.source_height == 300


def test_rgba_transparency_compositing() -> None:
    service = ImageProcessorService()
    img = Image.new("RGBA", (180, 180), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 40, 140, 140), fill=(245, 245, 245, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")

    result = service.convert_image(
        buf.getvalue(),
        filename="alpha.png",
        options=ConversionOptions(
            width=40,
            background_color="#ffffff",
            foreground_color="#111111",
            ramp="standard",
        ),
    )
    lines = result.ascii_art.split("\n")
    # Transparent corners composite onto white -> lightest char (' ') on light background.
    assert lines[0][0] == " "


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_supported_formats(fmt: str) -> None:
    service = ImageProcessorService()
    data = make_synthetic_portrait_bytes((220, 260), fmt=fmt)
    result = service.convert_image(data, options=ConversionOptions(width=60))
    assert result.metadata.source_format == fmt
    assert result.metadata.ascii_width == 60


def test_grayscale_and_solid_flat_image() -> None:
    service = ImageProcessorService()
    gray_data = make_synthetic_portrait_bytes((200, 200), fmt="PNG", mode="L")
    gray_res = service.convert_image(gray_data, options=ConversionOptions(width=50))
    assert gray_res.metadata.ascii_width == 50

    # Flat uniform image must not crash or trigger division-by-zero.
    flat = Image.new("RGB", (64, 64), (128, 128, 128))
    buf = io.BytesIO()
    flat.save(buf, format="PNG")
    flat_res = service.convert_image(buf.getvalue(), options=ConversionOptions(width=32))
    assert flat_res.status == "success"
    assert flat_res.metadata.ascii_width == 32


@pytest.mark.parametrize("ramp_name", list(CHARACTER_RAMPS.keys()))
def test_ramp_presets(ramp_name: str) -> None:
    service = ImageProcessorService()
    data = make_synthetic_portrait_bytes((160, 200))
    res = service.convert_image(
        data,
        options=ConversionOptions(width=48, ramp=ramp_name),
    )
    allowed_chars = set(CHARACTER_RAMPS[ramp_name]) | {"\n"}
    assert set(res.ascii_art).issubset(allowed_chars)
    assert res.metadata.ramp_name == ramp_name


def test_custom_ramp_and_invert_polarity() -> None:
    service = ImageProcessorService()
    data = make_synthetic_portrait_bytes((180, 220))
    normal = service.convert_image(
        data,
        options=ConversionOptions(width=50, custom_ramp="@+=.", invert=False),
    )
    inverted = service.convert_image(
        data,
        options=ConversionOptions(width=50, custom_ramp="@+=.", invert=True),
    )
    assert normal.metadata.ramp_name == "custom"
    assert set(normal.ascii_art.replace("\n", "")).issubset(set("@+=."))
    assert normal.ascii_art != inverted.ascii_art


@pytest.mark.parametrize("detail_level", ["low", "medium", "high", "ultra"])
def test_detail_levels_and_enhancements(detail_level: str) -> None:
    service = ImageProcessorService()
    data = make_synthetic_portrait_bytes((180, 220))
    res = service.convert_image(
        data,
        options=ConversionOptions(
            width=60,
            brightness=1.15,
            contrast=1.25,
            sharpness=1.6,
            detail_level=detail_level,
        ),
    )
    assert res.metadata.detail_level == detail_level
    assert res.metadata.brightness == 1.15
    assert res.metadata.contrast == 1.25
    assert res.metadata.sharpness == 1.6


def test_spacing_colors_and_aspect_ratio_override() -> None:
    service = ImageProcessorService()
    data = make_synthetic_portrait_bytes((200, 200))
    tight = service.convert_image(
        data,
        options=ConversionOptions(
            width=40,
            font_size=12,
            line_spacing=1.0,
            letter_spacing=0,
            padding=10,
            background_color="#fff",
            foreground_color="#000",
            char_aspect_ratio=0.5,
        ),
    )
    spaced = service.convert_image(
        data,
        options=ConversionOptions(
            width=40,
            font_size=12,
            line_spacing=1.4,
            letter_spacing=3,
            padding=28,
            background_color="#112233",
            foreground_color="#ddeeff",
            char_aspect_ratio=0.5,
        ),
    )
    assert tight.metadata.background_color == "#ffffff"
    assert tight.metadata.foreground_color == "#000000"
    assert tight.metadata.ascii_height == 20
    assert spaced.metadata.png_width > tight.metadata.png_width
    assert spaced.metadata.png_height > tight.metadata.png_height


def test_tall_portrait_clamps_height_preserving_ratio() -> None:
    service = ImageProcessorService()
    tall = make_synthetic_portrait_bytes((120, 1400))
    res = service.convert_image(tall, options=ConversionOptions(width=120))
    assert res.metadata.ascii_height <= service.settings.max_ascii_height
    assert res.metadata.ascii_width >= service.settings.min_ascii_width


def test_error_handling_cases() -> None:
    service = ImageProcessorService()

    with pytest.raises(EmptyFileError):
        service.convert_image(b"")

    with pytest.raises(InvalidImageError):
        service.convert_image(b"not-a-valid-image-payload")

    gif_buf = io.BytesIO()
    Image.new("RGB", (20, 20), (100, 100, 100)).save(gif_buf, format="GIF")
    with pytest.raises(UnsupportedFormatError):
        service.convert_image(gif_buf.getvalue())

    with pytest.raises(ConversionParameterError):
        service.convert_image(
            make_synthetic_portrait_bytes((50, 50)),
            options=ConversionOptions(width=5),
        )
    with pytest.raises(ConversionParameterError):
        service.convert_image(
            make_synthetic_portrait_bytes((50, 50)),
            options=ConversionOptions(background_color="invalid"),
        )
    with pytest.raises(ConversionParameterError):
        service.convert_image(
            make_synthetic_portrait_bytes((50, 50)),
            options=ConversionOptions(custom_ramp="x"),
        )


def test_processing_limits_enforced() -> None:
    # Small custom limits test memory safety guardrails cleanly without huge allocations.
    settings = Settings()
    settings.max_upload_size_mb = 0
    small_upload_service = ImageProcessorService(settings=settings)
    with pytest.raises(FileTooLargeError):
        small_upload_service.convert_image(b"12345")

    pixel_settings = Settings()
    pixel_settings.max_image_pixels = 5000
    pixel_service = ImageProcessorService(settings=pixel_settings)
    with pytest.raises(OutputLimitExceededError):
        pixel_service.convert_image(make_synthetic_portrait_bytes((100, 100)))

    png_settings = Settings()
    png_settings.max_output_png_pixels = 5000
    png_service = ImageProcessorService(settings=png_settings)
    with pytest.raises(OutputLimitExceededError):
        png_service.convert_image(
            make_synthetic_portrait_bytes((100, 100)),
            options=ConversionOptions(width=60, font_size=16),
        )
