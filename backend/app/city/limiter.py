"""A per-run rate limiter that keeps us under the city's 10 requests a second (risk R7)."""

import asyncio
import time


class RateLimiter:
    """Token bucket: at most `rate` requests per second, with bursts up to `rate`."""

    def __init__(self, rate: float) -> None:
        self._rate = rate
        self._capacity = max(1.0, rate)
        self._tokens = self._capacity
        self._updated = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                self._tokens = min(
                    self._capacity, self._tokens + (now - self._updated) * self._rate
                )
                self._updated = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                await asyncio.sleep((1 - self._tokens) / self._rate)


class LimiterRegistry:
    """One limiter per run key, created on first use."""

    def __init__(self, rate: float) -> None:
        self._rate = rate
        self._limiters: dict[str, RateLimiter] = {}

    def for_key(self, key: str) -> RateLimiter:
        if key not in self._limiters:
            self._limiters[key] = RateLimiter(self._rate)
        return self._limiters[key]
