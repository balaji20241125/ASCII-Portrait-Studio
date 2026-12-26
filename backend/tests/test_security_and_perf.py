"""Phase 7 tests: production security hardening, rate limiting, concurrency, and performance."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import time

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowRateLimiter, rate_limiter
from app.main import create_app
from app.services.image_processor import (
    ConversionOptions,
    ImageProcessorService,
    load_monospace_font,
)
from app.services.share_service import ShareNotConfiguredError, SharePayloadTooLargeError, ShareService
from tests.test_image_processor import make_synthetic_portrait_bytes


def _prod_settings(**overrides) -> Settings:
    cfg = Settings()
    cfg.environment = "production"
    cfg.cors_origins = ["https://ascii.example.com"]
    cfg.supabase_url = "https://demo.supabase.co"
    cfg.supabase_secret_key = "sb_secret_prod_dummy"
    cfg.supabase_service_role_key = ""
    for k, v in overrides.items():
        setattr(cfg, k, v)
    return cfg


def test_production_disables_docs_and_rejects_wildcard_cors() -> None:
    prod_app = create_app(settings=_prod_settings())
    client = TestClient(prod_app)

    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        create_app(settings=_prod_settings(cors_origins=["*"]))


def test_security_headers_and_cors_allowlist_enforced() -> None:
    prod_app = create_app(settings=_prod_settings())
    client = TestClient(prod_app)

    health = client.get("/health", headers={"Origin": "https://ascii.example.com"})
    assert health.status_code == 200
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"
    assert health.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in health.headers.get("permissions-policy", "")
    assert health.headers.get("access-control-allow-origin") == "https://ascii.example.com"
    # Credentials are disabled since no cookie/session auth is used.
    assert health.headers.get("access-control-allow-credentials") is None

    blocked = client.options(
        "/api/convert",
        headers={
            "Origin": "https://evil.example.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert blocked.headers.get("access-control-allow-origin") is None


def test_rate_limiter_prunes_stale_and_enforces_bucket_cap() -> None:
    limiter = SlidingWindowRateLimiter(max_buckets=12)
    for i in range(25):
        allowed, _ = limiter.check("test", f"10.0.0.{i}", limit=5, window_seconds=60)
        assert allowed is True
    assert limiter.bucket_count() <= 12

    # Tiny window expires entries quickly and resets cleanly.
    allowed, retry = limiter.check("short", "1.2.3.4", limit=1, window_seconds=1)
    assert allowed is True and retry == 0
    allowed2, retry2 = limiter.check("short", "1.2.3.4", limit=1, window_seconds=1)
    assert allowed2 is False and retry2 >= 1


def test_spoofed_x_forwarded_for_ignored_when_untrusted() -> None:
    cfg = _prod_settings(
        trust_proxy_headers=False,
        convert_rate_limit_per_minute=2,
    )
    test_app = create_app(settings=cfg)
    test_app.dependency_overrides[get_settings] = lambda: cfg
    client = TestClient(test_app)
    portrait = make_synthetic_portrait_bytes((120, 140), fmt="PNG")

    # Rotating X-Forwarded-For must NOT bypass rate limiting when proxy headers are untrusted.
    r1 = client.post(
        "/api/convert",
        files={"file": ("p.png", portrait, "image/png")},
        data={"width": "40"},
        headers={"X-Forwarded-For": "1.1.1.1"},
    )
    r2 = client.post(
        "/api/convert",
        files={"file": ("p.png", portrait, "image/png")},
        data={"width": "40"},
        headers={"X-Forwarded-For": "2.2.2.2"},
    )
    r3 = client.post(
        "/api/convert",
        files={"file": ("p.png", portrait, "image/png")},
        data={"width": "40"},
        headers={"X-Forwarded-For": "3.3.3.3"},
    )
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 429
    assert r3.json()["detail"]["code"] == "rate_limited"
    test_app.dependency_overrides.clear()


def test_export_rate_limit_enforced() -> None:
    cfg = _prod_settings(export_rate_limit_per_minute=1)
    test_app = create_app(settings=cfg)
    test_app.dependency_overrides[get_settings] = lambda: cfg
    client = TestClient(test_app)

    r1 = client.post("/api/export/png", json={"ascii_art": "@#@\n#@#", "scale": 1})
    r2 = client.post("/api/export/png", json={"ascii_art": "@#@\n#@#", "scale": 1})
    assert r1.status_code == 200
    assert r2.status_code == 429
    assert r2.json()["detail"]["code"] == "rate_limited"
    test_app.dependency_overrides.clear()


def test_share_service_enforces_https_in_prod_and_predecode_size_cap() -> None:
    insecure_cfg = _prod_settings(supabase_url="http://demo.supabase.co")
    insecure_service = ShareService(settings=insecure_cfg)
    with pytest.raises(ShareNotConfiguredError, match="HTTPS"):
        insecure_service._require_configured()

    tiny_cfg = _prod_settings(max_share_size_mb=0)
    tiny_service = ShareService(settings=tiny_cfg)
    big_b64 = base64.b64encode(b"x" * 200).decode("ascii")
    with pytest.raises(SharePayloadTooLargeError):
        tiny_service._decode_and_validate_png(big_b64)


def test_concurrent_conversions_and_font_cache_performance() -> None:
    load_monospace_font.cache_clear()
    service = ImageProcessorService()
    portrait = make_synthetic_portrait_bytes((320, 400), fmt="PNG")

    def run_once(width: int):
        return service.convert_image(
            portrait,
            filename=f"p_{width}.png",
            options=ConversionOptions(width=width, font_size=14, detail_level="high"),
        )

    # Warm font cache once so subsequent concurrent calls reliably hit cache.
    load_monospace_font(14)
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run_once, [60, 80, 100, 120]))
    elapsed = time.perf_counter() - started

    for expected_w, res in zip([60, 80, 100, 120], results):
        assert res.status == "success"
        assert res.metadata.ascii_width == expected_w
        assert res.metadata.png_width > 0

    cache_info = load_monospace_font.cache_info()
    assert cache_info.hits >= 4
    assert elapsed < 5.0
    rate_limiter.reset()
