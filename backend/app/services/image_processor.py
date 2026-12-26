"""High-quality ASCII portrait conversion engine using Pillow and NumPy."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import lru_cache
import io
from pathlib import Path
import re
import time
import warnings
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import (
    Image,
    ImageDraw,
    ImageEnhance,
    ImageFilter,
    ImageFont,
    ImageOps,
    UnidentifiedImageError,
)

from app.core.config import Settings, get_settings
from app.models.schemas import ConvertMetadata, ConvertResponse, DetailLevel, RampPreset

# Supported raster formats decoded from actual file bytes (not trusted by extension).
SUPPORTED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

# Character density ramps ordered from heaviest ink (darkest on white) to lightest (space).
CHARACTER_RAMPS: Dict[RampPreset, str] = {
    "standard": "@%#*+=-:. ",
    "detailed": (
        "$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]"
        "?-_+~<>i!lI;:,\"^`'. "
    ),
    "blocks": "█▓▒░ ",
    "minimal": "#+=:. ",
}

# Candidate monospace TrueType/OpenType fonts across Windows, Linux, and macOS.
MONOSPACE_FONT_CANDIDATES: List[str] = [
    r"C:\Windows\Fonts\consola.ttf",
    r"C:\Windows\Fonts\lucon.ttf",
    r"C:\Windows\Fonts\cour.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "/System/Library/Fonts/Monaco.ttf",
    "/Library/Fonts/Courier New.ttf",
    "DejaVuSansMono.ttf",
    "LiberationMono-Regular.ttf",
    "consola.ttf",
    "cour.ttf",
]

_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
_EXIF_ORIENTATION_TAG = 274


@dataclass(frozen=True)
class DetailPreset:
    """Image enhancement profile tuned for portrait facial clarity."""

    autocontrast_blend: float
    autocontrast_cutoff: float
    unsharp_radius: float
    unsharp_percent: int
    unsharp_threshold: int
    s_curve_strength: float


DETAIL_PRESETS: Dict[DetailLevel, DetailPreset] = {
    "low": DetailPreset(
        autocontrast_blend=0.15,
        autocontrast_cutoff=0.5,
        unsharp_radius=0.8,
        unsharp_percent=50,
        unsharp_threshold=4,
        s_curve_strength=0.0,
    ),
    "medium": DetailPreset(
        autocontrast_blend=0.35,
        autocontrast_cutoff=0.5,
        unsharp_radius=1.0,
        unsharp_percent=85,
        unsharp_threshold=3,
        s_curve_strength=0.12,
    ),
    "high": DetailPreset(
        autocontrast_blend=0.50,
        autocontrast_cutoff=0.8,
        unsharp_radius=1.1,
        unsharp_percent=125,
        unsharp_threshold=2,
        s_curve_strength=0.22,
    ),
    "ultra": DetailPreset(
        autocontrast_blend=0.65,
        autocontrast_cutoff=1.0,
        unsharp_radius=1.0,
        unsharp_percent=160,
        unsharp_threshold=2,
        s_curve_strength=0.32,
    ),
}


class ImageProcessingError(Exception):
    """Base domain exception carrying an HTTP status code and error code."""

    status_code: int = 400
    error_code: str = "image_processing_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class EmptyFileError(ImageProcessingError):
    status_code = 400
    error_code = "empty_file"


class FileTooLargeError(ImageProcessingError):
    status_code = 413
    error_code = "file_too_large"


class UnsupportedFormatError(ImageProcessingError):
    status_code = 415
    error_code = "unsupported_format"


class InvalidImageError(ImageProcessingError):
    status_code = 400
    error_code = "invalid_image"


class ConversionParameterError(ImageProcessingError):
    status_code = 422
    error_code = "invalid_parameter"


class OutputLimitExceededError(ImageProcessingError):
    status_code = 422
    error_code = "output_limit_exceeded"


@dataclass(frozen=True)
class ConversionOptions:
    """Validated parameters controlling ASCII mapping and PNG rendering."""

    width: int = 120
    brightness: float = 1.0
    contrast: float = 1.0
    sharpness: float = 1.2
    detail_level: DetailLevel = "medium"
    ramp: RampPreset = "detailed"
    custom_ramp: Optional[str] = None
    invert: bool = False
    font_size: int = 14
    line_spacing: float = 1.0
    letter_spacing: int = 0
    padding: int = 24
    background_color: str = "#0b1120"
    foreground_color: str = "#e2e8f0"
    char_aspect_ratio: Optional[float] = None


def parse_hex_color(value: str, field_name: str = "color") -> Tuple[Tuple[int, int, int], str]:
    """Validate and normalize a CSS hex color string to ((r, g, b), '#rrggbb')."""
    if not isinstance(value, str):
        raise ConversionParameterError(f"Invalid {field_name}: expected a hex color string.")
    cleaned = value.strip()
    if not _HEX_COLOR_RE.match(cleaned):
        raise ConversionParameterError(
            f"Invalid {field_name} '{value}'. Use #RGB or #RRGGBB hex format."
        )
    digits = cleaned[1:]
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    rgb = (int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16))
    return rgb, f"#{digits.lower()}"


def _relative_luminance(rgb: Tuple[int, int, int]) -> float:
    """Compute perceptual BT.601 luminance in [0, 255]."""
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


@lru_cache(maxsize=32)
def load_monospace_font(font_size: int) -> Tuple[ImageFont.ImageFont, str]:
    """Load the best available system monospace TrueType font with safe fallback."""
    for candidate in MONOSPACE_FONT_CANDIDATES:
        path = Path(candidate)
        if path.is_absolute() and not path.exists():
            continue
        try:
            font = ImageFont.truetype(str(candidate), size=font_size)
            return font, path.name
        except OSError:
            continue

    # Pillow >= 10.1 supports scalable default bitmap-vector font; fall back cleanly.
    try:
        font = ImageFont.load_default(size=font_size)
    except TypeError:
        font = ImageFont.load_default()
    return font, "pillow-default"


def measure_font_metrics(
    font: ImageFont.ImageFont,
    line_spacing: float,
    letter_spacing: int,
) -> Tuple[int, int, int]:
    """Measure consistent monospace cell width, cell height, and baseline y-offset."""
    # Advance width across common ASCII glyphs avoids clipping wide characters like 'W' or '@'.
    sample_chars = "M@W#"
    advance_values: List[float] = []
    for ch in sample_chars:
        if hasattr(font, "getlength"):
            advance_values.append(float(font.getlength(ch)))
        else:
            bbox = font.getbbox(ch)
            advance_values.append(float(bbox[2] - bbox[0]))

    glyph_width = max(1.0, max(advance_values))
    cell_width = max(1, int(round(glyph_width)) + letter_spacing)

    if hasattr(font, "getmetrics"):
        ascent, descent = font.getmetrics()
        raw_height = max(1, ascent + descent)
        y_offset = 0
    else:
        bbox = font.getbbox("Ag")
        raw_height = max(1, bbox[3] - bbox[1])
        y_offset = -bbox[1]

    cell_height = max(1, int(round(raw_height * line_spacing)))
    return cell_width, cell_height, y_offset


class ImageProcessorService:
    """Service layer dedicated to portrait-to-ASCII image processing."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings

    @property
    def settings(self) -> Settings:
        return self._settings if self._settings is not None else get_settings()

    def validate_options(self, options: ConversionOptions) -> Tuple[
        str,
        str,
        Tuple[int, int, int],
        str,
        Tuple[int, int, int],
        str,
    ]:
        """Validate numeric ranges, ramp choices, detail level, and color strings."""
        cfg = self.settings

        if not (cfg.min_ascii_width <= options.width <= cfg.max_ascii_width):
            raise ConversionParameterError(
                f"Character width must be between {cfg.min_ascii_width} and {cfg.max_ascii_width}."
            )
        if not (0.2 <= options.brightness <= 2.5):
            raise ConversionParameterError("Brightness must be between 0.2 and 2.5.")
        if not (0.2 <= options.contrast <= 2.5):
            raise ConversionParameterError("Contrast must be between 0.2 and 2.5.")
        if not (0.0 <= options.sharpness <= 3.0):
            raise ConversionParameterError("Sharpness must be between 0.0 and 3.0.")
        if options.detail_level not in DETAIL_PRESETS:
            allowed = ", ".join(DETAIL_PRESETS.keys())
            raise ConversionParameterError(f"Detail level must be one of: {allowed}.")
        if not (cfg.min_font_size <= options.font_size <= cfg.max_font_size):
            raise ConversionParameterError(
                f"Font size must be between {cfg.min_font_size} and {cfg.max_font_size}."
            )
        if not (0.8 <= options.line_spacing <= 2.0):
            raise ConversionParameterError("Line spacing must be between 0.8 and 2.0.")
        if not (0 <= options.letter_spacing <= 12):
            raise ConversionParameterError("Letter spacing must be between 0 and 12 pixels.")
        if not (0 <= options.padding <= 120):
            raise ConversionParameterError("Padding must be between 0 and 120 pixels.")
        if options.char_aspect_ratio is not None and not (0.3 <= options.char_aspect_ratio <= 1.0):
            raise ConversionParameterError("char_aspect_ratio must be between 0.3 and 1.0.")

        bg_rgb, bg_hex = parse_hex_color(options.background_color, "background_color")
        fg_rgb, fg_hex = parse_hex_color(options.foreground_color, "foreground_color")

        if options.custom_ramp is not None and options.custom_ramp != "":
            ramp_chars = options.custom_ramp.replace("\r", "").replace("\n", "")
            if len(ramp_chars) < 2 or len(ramp_chars) > 128:
                raise ConversionParameterError(
                    "custom_ramp must contain between 2 and 128 printable characters."
                )
            if any(ord(ch) < 32 for ch in ramp_chars):
                raise ConversionParameterError(
                    "custom_ramp must not contain control characters."
                )
            ramp_name = "custom"
        else:
            if options.ramp not in CHARACTER_RAMPS:
                allowed = ", ".join(CHARACTER_RAMPS.keys())
                raise ConversionParameterError(f"Ramp must be one of: {allowed}.")
            ramp_chars = CHARACTER_RAMPS[options.ramp]
            ramp_name = options.ramp

        return ramp_name, ramp_chars, bg_rgb, bg_hex, fg_rgb, fg_hex

    def _decode_and_orient_image(
        self,
        image_bytes: bytes,
        bg_rgb: Tuple[int, int, int],
    ) -> Tuple[Image.Image, str, Tuple[int, int], bool]:
        """Validate, decode, EXIF-orient, and convert raw bytes to grayscale Image."""
        if not image_bytes:
            raise EmptyFileError("Uploaded file is empty.")

        max_bytes = self.settings.max_upload_size_bytes
        if len(image_bytes) > max_bytes:
            raise FileTooLargeError(
                f"Uploaded file exceeds the {self.settings.max_upload_size_mb} MB limit."
            )

        # Explicitly guard against decompression bombs before decoding full pixel data.
        previous_max_pixels = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = self.settings.max_image_pixels
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                raw = Image.open(io.BytesIO(image_bytes))
            with raw:
                source_format = (raw.format or "").upper()
                if source_format not in SUPPORTED_IMAGE_FORMATS:
                    allowed = ", ".join(sorted(SUPPORTED_IMAGE_FORMATS))
                    raise UnsupportedFormatError(
                        f"Unsupported image format '{source_format or 'unknown'}'. "
                        f"Supported formats: {allowed}."
                    )

                raw_w, raw_h = raw.size
                if raw_w <= 0 or raw_h <= 0:
                    raise InvalidImageError("Image has invalid dimensions.")
                if raw_w * raw_h > self.settings.max_image_pixels:
                    raise OutputLimitExceededError(
                        f"Image resolution ({raw_w}x{raw_h}) exceeds the maximum "
                        f"allowed limit of {self.settings.max_image_pixels:,} pixels."
                    )

                exif = raw.getexif()
                orientation = exif.get(_EXIF_ORIENTATION_TAG, 1) if exif else 1
                exif_applied = orientation != 1

                # Force frame 0 for multi-frame images such as animated WEBP.
                if getattr(raw, "is_animated", False):
                    raw.seek(0)

                raw.load()
                oriented = ImageOps.exif_transpose(raw)
                oriented_size = oriented.size

                # Composite alpha cleanly onto the target background color before grayscale conversion.
                if oriented.mode in ("RGBA", "LA") or (
                    oriented.mode == "P" and "transparency" in oriented.info
                ):
                    rgba = oriented.convert("RGBA")
                    backdrop = Image.new("RGBA", rgba.size, (*bg_rgb, 255))
                    composited = Image.alpha_composite(backdrop, rgba).convert("RGB")
                else:
                    composited = oriented.convert("RGB")

                grayscale = composited.convert("L")
                return grayscale, source_format, oriented_size, exif_applied
        except ImageProcessingError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise OutputLimitExceededError(
                "Image exceeds safe pixel limits and cannot be processed."
            ) from exc
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise InvalidImageError(
                "Could not decode image. Ensure the file is a valid JPG, PNG, or WEBP portrait."
            ) from exc
        finally:
            Image.MAX_IMAGE_PIXELS = previous_max_pixels

    def _enhance_for_portrait(
        self,
        grayscale: Image.Image,
        target_width: int,
        target_height: int,
        options: ConversionOptions,
    ) -> np.ndarray:
        """Apply portrait-tuned resizing, tonal shaping, brightness, contrast, and sharpness."""
        preset = DETAIL_PRESETS[options.detail_level]

        # Pre-cap extremely large images before ImageEnhance passes to keep memory bounded.
        max_work_width = max(target_width * 4, 800)
        work = grayscale
        if work.width > max_work_width:
            scale = max_work_width / float(work.width)
            work_h = max(1, int(round(work.height * scale)))
            work = work.resize((max_work_width, work_h), Image.Resampling.LANCZOS)

        # Gentle blend with autocontrast improves facial separation without clipping skin highlights.
        if preset.autocontrast_blend > 0:
            auto = ImageOps.autocontrast(work, cutoff=preset.autocontrast_cutoff)
            work = Image.blend(work, auto, alpha=preset.autocontrast_blend)

        if options.brightness != 1.0:
            work = ImageEnhance.Brightness(work).enhance(options.brightness)
        if options.contrast != 1.0:
            work = ImageEnhance.Contrast(work).enhance(options.contrast)

        # Downsample/resample with high-quality Lanczos filter to exact ASCII grid dimensions.
        resized = work.resize((target_width, target_height), Image.Resampling.LANCZOS)

        # Apply subtle unsharp mask + user sharpness after resizing so eyes, lips, and hair stay crisp.
        if preset.unsharp_percent > 0 and min(target_width, target_height) >= 4:
            resized = resized.filter(
                ImageFilter.UnsharpMask(
                    radius=preset.unsharp_radius,
                    percent=preset.unsharp_percent,
                    threshold=preset.unsharp_threshold,
                )
            )
        if options.sharpness != 1.0:
            resized = ImageEnhance.Sharpness(resized).enhance(options.sharpness)

        arr = np.asarray(resized, dtype=np.float32) / 255.0

        # Smooth S-curve boosts midtone facial contrast while keeping shadows/highlights natural.
        if preset.s_curve_strength > 0:
            k = preset.s_curve_strength
            curved = 0.5 + 0.5 * np.tanh((arr - 0.5) * (2.0 + 3.0 * k)) / np.tanh(
                1.0 + 1.5 * k
            )
            arr = (1.0 - k) * arr + k * curved

        return np.clip(arr, 0.0, 1.0)

    def _map_pixels_to_ascii(
        self,
        pixels: np.ndarray,
        ramp_chars: str,
        dark_to_light: bool,
    ) -> str:
        """Vectorized mapping from normalized [0, 1] luminance matrix to ASCII text."""
        num_chars = len(ramp_chars)
        ramp_array = np.array(list(ramp_chars), dtype="<U1")

        # dark_to_light=True: dark pixels (0) -> ramp[0] ('@'), light pixels (1) -> ramp[-1] (' ')
        # dark_to_light=False: bright pixels (1) -> ramp[0] ('@'), dark pixels (0) -> ramp[-1] (' ')
        tone = pixels if dark_to_light else (1.0 - pixels)
        indices = np.rint(tone * (num_chars - 1)).astype(np.int32)
        indices = np.clip(indices, 0, num_chars - 1)

        char_matrix = ramp_array[indices]
        return "\n".join("".join(row) for row in char_matrix.tolist())

    def _render_ascii_png(
        self,
        ascii_art: str,
        font: ImageFont.ImageFont,
        cell_width: int,
        cell_height: int,
        y_offset: int,
        bg_rgb: Tuple[int, int, int],
        fg_rgb: Tuple[int, int, int],
        padding: int,
        letter_spacing: int,
        max_pixels: Optional[int] = None,
    ) -> Tuple[bytes, int, int]:
        """Render ASCII text onto a high-resolution PNG using a monospace font."""
        lines = ascii_art.split("\n")
        num_rows = len(lines)
        num_cols = max((len(line) for line in lines), default=1)

        png_width = num_cols * cell_width + padding * 2
        png_height = num_rows * cell_height + padding * 2
        pixel_limit = (
            max_pixels if max_pixels is not None else self.settings.max_output_png_pixels
        )

        if png_width * png_height > pixel_limit:
            raise OutputLimitExceededError(
                f"Rendered PNG dimensions ({png_width}x{png_height}) exceed the maximum "
                f"allowed limit of {pixel_limit:,} pixels. "
                "Choose a lower export resolution, font size, spacing, or padding."
            )

        canvas = Image.new("RGB", (png_width, png_height), color=bg_rgb)
        draw = ImageDraw.Draw(canvas)

        if letter_spacing == 0:
            for row_idx, line in enumerate(lines):
                y = padding + row_idx * cell_height + y_offset
                draw.text((padding, y), line, fill=fg_rgb, font=font)
        else:
            for row_idx, line in enumerate(lines):
                y = padding + row_idx * cell_height + y_offset
                for col_idx, ch in enumerate(line):
                    if ch == " ":
                        continue
                    x = padding + col_idx * cell_width
                    draw.text((x, y), ch, fill=fg_rgb, font=font)

        buffer = io.BytesIO()
        canvas.save(buffer, format="PNG", compress_level=6)
        return buffer.getvalue(), png_width, png_height

    def convert_image(
        self,
        image_bytes: bytes,
        filename: Optional[str] = None,
        options: Optional[ConversionOptions] = None,
    ) -> ConvertResponse:
        """Convert uploaded image bytes into high-quality ASCII text and PNG output."""
        started = time.perf_counter()
        opts = options if options is not None else ConversionOptions(
            width=self.settings.default_ascii_width,
            font_size=self.settings.default_font_size,
        )

        ramp_name, ramp_chars, bg_rgb, bg_hex, fg_rgb, fg_hex = self.validate_options(opts)
        grayscale, source_format, (src_w, src_h), exif_applied = self._decode_and_orient_image(
            image_bytes=image_bytes,
            bg_rgb=bg_rgb,
        )

        font, font_name = load_monospace_font(opts.font_size)
        cell_width, cell_height, y_offset = measure_font_metrics(
            font=font,
            line_spacing=opts.line_spacing,
            letter_spacing=opts.letter_spacing,
        )

        # Preserve visual aspect ratio using actual monospace cell proportions unless overridden.
        if opts.char_aspect_ratio is not None:
            char_aspect = opts.char_aspect_ratio
        else:
            char_aspect = max(0.3, min(1.0, cell_width / float(cell_height)))

        target_width = opts.width
        target_height = max(1, int(round(target_width * (src_h / float(src_w)) * char_aspect)))
        if target_height > self.settings.max_ascii_height:
            target_height = self.settings.max_ascii_height
            # Recompute width so tall portraits keep their exact natural proportions within limits.
            target_width = max(
                self.settings.min_ascii_width,
                min(
                    self.settings.max_ascii_width,
                    int(round(target_height * (src_w / float(src_h)) / char_aspect)),
                ),
            )

        pixels = self._enhance_for_portrait(
            grayscale=grayscale,
            target_width=target_width,
            target_height=target_height,
            options=opts,
        )

        # Automatically align polarity with background brightness, then honor explicit invert toggle.
        light_background = _relative_luminance(bg_rgb) >= 128.0
        dark_to_light = light_background if not opts.invert else (not light_background)

        ascii_art = self._map_pixels_to_ascii(
            pixels=pixels,
            ramp_chars=ramp_chars,
            dark_to_light=dark_to_light,
        )

        png_bytes, png_width, png_height = self._render_ascii_png(
            ascii_art=ascii_art,
            font=font,
            cell_width=cell_width,
            cell_height=cell_height,
            y_offset=y_offset,
            bg_rgb=bg_rgb,
            fg_rgb=fg_rgb,
            padding=opts.padding,
            letter_spacing=opts.letter_spacing,
        )

        image_b64 = base64.b64encode(png_bytes).decode("ascii")
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        metadata = ConvertMetadata(
            filename=filename,
            source_format=source_format,
            source_width=src_w,
            source_height=src_h,
            exif_orientation_applied=exif_applied,
            ascii_width=target_width,
            ascii_height=target_height,
            character_count=len(ascii_art),
            png_width=png_width,
            png_height=png_height,
            font_name=font_name,
            font_size=opts.font_size,
            char_aspect_ratio=round(char_aspect, 4),
            ramp_name=ramp_name,
            ramp_length=len(ramp_chars),
            detail_level=opts.detail_level,
            inverted=opts.invert,
            background_color=bg_hex,
            foreground_color=fg_hex,
            line_spacing=opts.line_spacing,
            letter_spacing=opts.letter_spacing,
            padding=opts.padding,
            brightness=opts.brightness,
            contrast=opts.contrast,
            sharpness=opts.sharpness,
            processing_time_ms=elapsed_ms,
        )

        return ConvertResponse(
            status="success",
            ascii_art=ascii_art,
            image_base64=image_b64,
            image_data_url=f"data:image/png;base64,{image_b64}",
            image_format="png",
            metadata=metadata,
        )

    def render_ascii_export_png(
        self,
        ascii_art: str,
        *,
        scale: int = 1,
        font_size: int = 14,
        line_spacing: float = 1.0,
        letter_spacing: int = 0,
        padding: int = 24,
        background_color: str = "#0b1120",
        foreground_color: str = "#e2e8f0",
    ) -> Tuple[bytes, int, int, str]:
        """Re-render already-generated ASCII text at a target export scale (no re-conversion)."""
        normalized = ascii_art.replace("\r\n", "\n").replace("\r", "\n")
        if not normalized or not normalized.strip():
            raise ConversionParameterError("ASCII art content is empty and cannot be exported.")

        lines = normalized.split("\n")
        cfg = self.settings
        if len(lines) > cfg.max_ascii_height:
            raise OutputLimitExceededError(
                f"ASCII row count ({len(lines)}) exceeds the maximum limit of {cfg.max_ascii_height}."
            )
        max_cols = max((len(line) for line in lines), default=0)
        if max_cols == 0 or max_cols > cfg.max_ascii_width:
            raise OutputLimitExceededError(
                f"ASCII width ({max_cols}) must be between 1 and {cfg.max_ascii_width} characters."
            )

        if scale not in (1, 2, 3):
            raise ConversionParameterError("Export scale must be 1, 2, or 3.")
        if not (cfg.min_font_size <= font_size <= cfg.max_font_size):
            raise ConversionParameterError(
                f"Font size must be between {cfg.min_font_size} and {cfg.max_font_size}."
            )
        if not (0.8 <= line_spacing <= 2.0):
            raise ConversionParameterError("Line spacing must be between 0.8 and 2.0.")
        if not (0 <= letter_spacing <= 12):
            raise ConversionParameterError("Letter spacing must be between 0 and 12 pixels.")
        if not (0 <= padding <= 120):
            raise ConversionParameterError("Padding must be between 0 and 120 pixels.")

        bg_rgb, _ = parse_hex_color(background_color, "background_color")
        fg_rgb, _ = parse_hex_color(foreground_color, "foreground_color")

        scaled_font_size = font_size * scale
        scaled_letter_spacing = letter_spacing * scale
        scaled_padding = padding * scale

        font, font_name = load_monospace_font(scaled_font_size)
        cell_width, cell_height, y_offset = measure_font_metrics(
            font=font,
            line_spacing=line_spacing,
            letter_spacing=scaled_letter_spacing,
        )

        png_bytes, png_width, png_height = self._render_ascii_png(
            ascii_art=normalized,
            font=font,
            cell_width=cell_width,
            cell_height=cell_height,
            y_offset=y_offset,
            bg_rgb=bg_rgb,
            fg_rgb=fg_rgb,
            padding=scaled_padding,
            letter_spacing=scaled_letter_spacing,
            max_pixels=cfg.max_export_png_pixels,
        )
        return png_bytes, png_width, png_height, font_name


image_processor_service = ImageProcessorService()
