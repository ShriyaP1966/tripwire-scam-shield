"""In-memory token bucket per client IP (single instance, so no shared store is needed)."""

from __future__ import annotations

import math
import threading
import time


class TokenBucket:
    """In-memory token bucket per client key, with a bounded number of tracked clients."""

    def __init__(self, per_minute: int, max_clients: int = 10_000):
        """Allow ``per_minute`` requests per client and track at most ``max_clients`` keys."""
        self.capacity = float(max(1, per_minute))
        self.rate = self.capacity / 60.0
        self.max_clients = max_clients
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def take(self, key: str, now: float | None = None) -> float:
        """Consume one token. Returns 0 if allowed, else seconds to wait."""
        now = time.monotonic() if now is None else now
        with self._lock:
            tokens, last = self._buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            if tokens >= 1:
                self._buckets[key] = (tokens - 1, now)
                self._prune(now)
                return 0.0
            self._buckets[key] = (tokens, now)
            return (1 - tokens) / self.rate

    def _prune(self, now: float) -> None:
        if len(self._buckets) <= self.max_clients:
            return
        full_after = self.capacity / self.rate
        for k, (_, last) in list(self._buckets.items()):
            if now - last > full_after:
                del self._buckets[k]


def retry_after_header(wait: float) -> str:
    """Seconds to send in ``Retry-After``, rounded up and at least 1."""
    return str(max(1, math.ceil(wait)))
