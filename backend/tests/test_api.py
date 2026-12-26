"""API integration tests for FastAPI endpoints, conversion contract, and CORS."""

from __future__ import annotations

import base64
import io

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from tests.test_image_processor import make_synthetic_portrait_bytes

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "ASCII Portrait Generator API"
    assert payload["status"] == "running"
    assert payload["version"] == "0.1.0"
    assert "v1.0" in payload["phase"]


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "ASCII Portrait Generator API"


def test_convert_endpoint_success_with_options() -> None:
    portrait = make_synthetic_portrait_bytes((320, 400), fmt="JPEG")
    response = client.post(
        "/api/convert",
        files={"file": ("portrait.jpg", portrait, "image/jpeg")},
        data={
            "width": "80",
            "brightness": "1.05",
            "contrast": "1.15",
            "sharpness": "1.3",
            "detail_level": "high",
            "ramp": "standard",
            "invert": "false",
            "font_size": "12",
            "line_spacing": "1.05",
            "letter_spacing": "0",
            "padding": "16",
            "background_color": "#0b1120",
            "foreground_color": "#e2e8f0",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["image_format"] == "png"
    assert payload["image_data_url"].startswith("data:image/png;base64,")

    meta = payload["metadata"]
    assert meta["filename"] == "portrait.jpg"
    assert meta["source_format"] == "JPEG"
    assert meta["ascii_width"] == 80
    assert meta["detail_level"] == "high"
    assert meta["ramp_name"] == "standard"
    assert meta["character_count"] == len(payload["ascii_art"])
    assert meta["processing_time_ms"] >= 0

    png_bytes = base64.b64decode(payload["image_base64"])
    with Image.open(io.BytesIO(png_bytes)) as img:
        assert img.format == "PNG"
        assert img.size == (meta["png_width"], meta["png_height"])


def test_convert_endpoint_missing_file_returns_422() -> None:
    response = client.post("/api/convert")
    assert response.status_code == 422


def test_convert_endpoint_empty_file_returns_400() -> None:
    response = client.post(
        "/api/convert",
        files={"file": ("empty.png", b"", "image/png")},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "empty_file"


def test_convert_endpoint_invalid_image_returns_400() -> None:
    response = client.post(
        "/api/convert",
        files={"file": ("broken.png", b"not-an-image", "image/png")},
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "invalid_image"


def test_convert_endpoint_unsupported_format_returns_415() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (80, 120, 200)).save(buf, format="GIF")
    response = client.post(
        "/api/convert",
        files={"file": ("anim.gif", buf.getvalue(), "image/gif")},
    )
    assert response.status_code == 415
    assert response.json()["detail"]["code"] == "unsupported_format"


def test_convert_endpoint_invalid_parameter_returns_422() -> None:
    portrait = make_synthetic_portrait_bytes((120, 120), fmt="PNG")
    response = client.post(
        "/api/convert",
        files={"file": ("portrait.png", portrait, "image/png")},
        data={"width": "9999"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_parameter"


def test_cors_allows_localhost_5173() -> None:
    response = client.options(
        "/api/convert",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
