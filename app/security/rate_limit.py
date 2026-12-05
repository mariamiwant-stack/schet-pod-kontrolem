"""Простой in-memory rate limiter для одного инстанса."""

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request

from app.settings import get_settings


class InMemoryRateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self.limit = max(1, limit)
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window_seconds:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True


_limiter: InMemoryRateLimiter | None = None


def get_limiter() -> InMemoryRateLimiter:
    global _limiter
    if _limiter is None:
        _limiter = InMemoryRateLimiter(get_settings().rate_limit_per_minute)
    return _limiter


def reset_limiter() -> None:
    global _limiter
    _limiter = None


async def rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    if not get_limiter().allow(f"{client}:{request.url.path}"):
        raise HTTPException(status_code=429, detail="Слишком много запросов")
