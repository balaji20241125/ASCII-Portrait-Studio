"""Shared pytest fixtures for backend test isolation."""

import pytest

from app.core.rate_limit import rate_limiter


@pytest.fixture(autouse=True)
def _reset_rate_limiter_between_tests():
    rate_limiter.reset()
    yield
    rate_limiter.reset()
