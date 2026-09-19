"""Small, dependency-free request guards used before infrastructure limits.

These controls reduce accidental abuse and low-volume application attacks. They
do not replace a shared Redis limiter, reverse-proxy limits, a WAF, or DDoS
protection when the service runs with multiple workers or replicas.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from threading import Lock
from typing import Callable


@dataclass(frozen=True)
class RateLimitRule:
    requests: int
    window_seconds: int

    def __post_init__(self) -> None:
        if self.requests < 1 or self.window_seconds < 1:
            raise ValueError("Rate limits must be positive")


class FixedWindowLimiter:
    """A bounded per-process limiter with deterministic retry information."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_buckets: int = 10_000,
    ) -> None:
        self._clock = clock
        self._max_buckets = max(100, max_buckets)
        self._buckets: dict[str, tuple[float, int]] = {}
        self._lock = Lock()

    def check(self, key: str, rule: RateLimitRule) -> int:
        """Record one request; return zero or Retry-After seconds when denied."""
        now = self._clock()
        with self._lock:
            if len(self._buckets) >= self._max_buckets:
                self._discard_expired(now, rule.window_seconds)

            started_at, count = self._buckets.get(key, (now, 0))
            elapsed = now - started_at
            if elapsed >= rule.window_seconds:
                started_at, count = now, 0

            if count >= rule.requests:
                return max(1, math.ceil(rule.window_seconds - elapsed))

            self._buckets[key] = (started_at, count + 1)
            return 0

    def _discard_expired(self, now: float, window_seconds: int) -> None:
        expired = [
            key
            for key, (started_at, _) in self._buckets.items()
            if now - started_at >= window_seconds
        ]
        for key in expired:
            self._buckets.pop(key, None)

        while len(self._buckets) >= self._max_buckets:
            self._buckets.pop(next(iter(self._buckets)))
