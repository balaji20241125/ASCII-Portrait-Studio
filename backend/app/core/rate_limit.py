"""Thread-safe in-memory sliding-window rate limiter with bounded memory.

Suitable for single-instance deployments. For multi-replica production setups,
pair with reverse-proxy or Redis-backed rate limiting.
"""

from __future__ import annotations

from collections import defaultdict, deque
import threading
import time
from typing import Deque, Dict, Tuple

from fastapi import Request

from app.core.config import Settings

DEFAULT_MAX_BUCKETS = 10_000


def get_client_ip(request: Request, settings: Settings) -> str:
    """Resolve client IP safely; only trust X-Forwarded-For behind a configured proxy."""
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            first_ip = forwarded.split(",")[0].strip()
            if first_ip:
                return first_ip[:64]
    return request.client.host if request.client else "unknown"


class SlidingWindowRateLimiter:
    """Tracks request timestamps per (scope, client_key) with stale-entry eviction."""

    def __init__(self, max_buckets: int = DEFAULT_MAX_BUCKETS) -> None:
        self._lock = threading.Lock()
        self._max_buckets = max(10, max_buckets)
        self._buckets: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
        self._ops = 0

    def _prune_stale_locked(self, cutoff: float) -> None:
        stale_keys = [
            key
            for key, timestamps in self._buckets.items()
            if not timestamps or timestamps[-1] <= cutoff
        ]
        for key in stale_keys:
            del self._buckets[key]

    def check(
        self,
        scope: str,
        client_key: str,
        limit: int,
        window_seconds: int = 60,
    ) -> Tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        if limit <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - window_seconds
        bucket_key = (scope, (client_key or "unknown")[:64])

        with self._lock:
            self._ops += 1
            if self._ops % 256 == 0 or len(self._buckets) >= self._max_buckets:
                self._prune_stale_locked(cutoff)

            # Hard cap fallback if all buckets remain active (evict oldest bucket).
            if bucket_key not in self._buckets and len(self._buckets) >= self._max_buckets:
                oldest_key = min(
                    self._buckets.keys(),
                    key=lambda k: self._buckets[k][-1] if self._buckets[k] else 0.0,
                )
                del self._buckets[oldest_key]

            timestamps = self._buckets[bucket_key]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                retry_after = max(1, int(round(window_seconds - (now - timestamps[0]))))
                return False, retry_after

            timestamps.append(now)
            return True, 0

    def bucket_count(self) -> int:
        with self._lock:
            return len(self._buckets)

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets (useful for tests)."""
        with self._lock:
            self._buckets.clear()
            self._ops = 0


rate_limiter = SlidingWindowRateLimiter()
