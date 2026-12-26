"""Tests for Phase 5 high-resolution PNG export endpoint and Unicode rendering."""

from __future__ import annotations

import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.main import app
from app.routes.export import _sanitize_download_filename
from app.services.image_processor import (
    ConversionParameterError,
    ImageProcessorService,
    OutputLimitExceededError,
)
import pytest

client = TestClient(app)


def test_export_filename_sanitization() -> None:
    assert _sanitize_download_filename("My Portrait!.png") == "My-Portrait.png"
    assert _sanitize_download_filename("../../evil/name") == "evil-name.png"
    assert _sanitize_download_filename("   ") == "ascii-portrait.png"
    assert _sanitize_download_filename(None) == "ascii-portrait.png"


def test_export_png_scaling_preserves_colors_and_proportions() -> None:
    ascii_art = "\n".join(["@%#*+=-:. " * 4 for _ in range(20)])
    base = client.post(
        "/api/export/png",
        json={
            "ascii_art": ascii_art,
            "filename": "studio portrait 1x.png",
            "scale": 1,
            "font_size": 12,
            "line_spacing": 1.1,
            "letter_spacing": 1,
            "padding": 16,
            "background_color": "#112233",
            "foreground_color": "#a7f3d0",
        },
    )
    high = client.post(
        "/api/export/png",
        json={
            "ascii_art": ascii_art,
            "filename": "studio portrait 2x.png",
            "scale": 2,
            "font_size": 12,
            "line_spacing": 1.1,
            "letter_spacing": 1,
            "padding": 16,
            "background_color": "#112233",
            "foreground_color": "#a7f3d0",
        },
    )
    ultra = client.post(
        "/api/export/png",
        json={
            "ascii_art": ascii_art,
            "filename": "studio portrait 3x.png",
            "scale": 3,
            "font_size": 12,
            "line_spacing": 1.1,
            "letter_spacing": 1,
            "padding": 16,
            "background_color": "#112233",
            "foreground_color": "#a7f3d0",
        },
    )

    assert base.status_code == 200
    assert high.status_code == 200
    assert ultra.status_code == 200
    assert base.headers["content-type"] == "image/png"
    assert 'filename="studio-portrait-2x.png"' in high.headers["content-disposition"]

    with Image.open(io.BytesIO(base.content)) as img1, Image.open(
        io.BytesIO(high.content)
    ) as img2, Image.open(io.BytesIO(ultra.content)) as img3:
        assert img1.size == (
            int(base.headers["x-export-width"]),
            int(base.headers["x-export-height"]),
        )
        assert img2.width > img1.width and img2.height > img1.height
        assert img3.width > img2.width and img3.height > img2.height

        # Proportions remain consistent across scales.
        ratio1 = img1.width / img1.height
        ratio3 = img3.width / img3.height
        assert abs(ratio3 - ratio1) / ratio1 < 0.08

        # Background color preserved exactly at top-left corner (#112233 -> 17, 34, 51).
        arr = np.asarray(img2)
        assert tuple(int(c) for c in arr[0, 0]) == (17, 34, 51)
        assert float(arr.std()) > 5.0


def test_export_png_supports_unicode_blocks() -> None:
    block_art = "\n".join(["█▓▒░ █▓▒░" for _ in range(10)])
    response = client.post(
        "/api/export/png",
        json={
            "ascii_art": block_art,
            "filename": "blocks-unicode.png",
            "scale": 2,
            "background_color": "#0a0f1c",
            "foreground_color": "#38bdf8",
        },
    )
    assert response.status_code == 200
    with Image.open(io.BytesIO(response.content)) as img:
        assert img.format == "PNG"
        arr = np.asarray(img)
        assert float(arr.std()) > 5.0


def test_export_png_validation_and_limits() -> None:
    empty_res = client.post("/api/export/png", json={"ascii_art": "   \n  "})
    assert empty_res.status_code == 422
    assert empty_res.json()["detail"]["code"] == "invalid_parameter"

    bad_color = client.post(
        "/api/export/png",
        json={"ascii_art": "@#@\n#@#", "background_color": "not-hex"},
    )
    assert bad_color.status_code == 422
    assert bad_color.json()["detail"]["code"] == "invalid_parameter"

    bad_scale = client.post(
        "/api/export/png",
        json={"ascii_art": "@#@\n#@#", "scale": 5},
    )
    assert bad_scale.status_code == 422

    # Service-level export pixel limit prevents excessive memory usage.
    cfg = Settings()
    cfg.max_export_png_pixels = 2000
    limited_service = ImageProcessorService(settings=cfg)
    with pytest.raises(OutputLimitExceededError):
        limited_service.render_ascii_export_png(
            "\n".join(["@" * 40 for _ in range(30)]),
            scale=3,
            font_size=14,
        )

    with pytest.raises(ConversionParameterError):
        limited_service.render_ascii_export_png("", scale=1)
