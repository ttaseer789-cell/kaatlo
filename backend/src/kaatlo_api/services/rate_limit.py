"""Rate limiting with Redis backend and clean in-memory fallback."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Protocol

from fastapi import Depends, HTTPException, Request, status

from kaatlo_api.config import Settings, get_settings


class RateLimiter(Protocol):
    def check_and_increment(self, bucket_key: str, limit: int, window_seconds: int) -> bool:
        """Return True if allowed, False if rate limit exceeded."""


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter for tests and Redis-free local dev."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_increment(self, bucket_key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            q = self._hits[bucket_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RedisRateLimiter:
    """Fixed-window atomic Redis rate limiter with graceful fallback on connection error."""

    def __init__(self, redis_url: str, fallback: InMemoryRateLimiter) -> None:
        import redis

        self._client = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=1.5)
        self._fallback = fallback

    def check_and_increment(self, bucket_key: str, limit: int, window_seconds: int) -> bool:
        try:
            pipe = self._client.pipeline()
            pipe.incr(bucket_key)
            pipe.expire(bucket_key, window_seconds, nx=True)
            count, _ = pipe.execute()
            return int(count) <= limit
        except Exception:
            return self._fallback.check_and_increment(bucket_key, limit, window_seconds)


_in_memory_limiter = InMemoryRateLimiter()
_limiter_instance: RateLimiter | None = None


def get_rate_limiter(settings: Settings | None = None) -> RateLimiter:
    global _limiter_instance
    if _limiter_instance is not None:
        return _limiter_instance
    cfg = settings or get_settings()
    if cfg.redis_url:
        _limiter_instance = RedisRateLimiter(cfg.redis_url, _in_memory_limiter)
    else:
        _limiter_instance = _in_memory_limiter
    return _limiter_instance


def reset_rate_limiter_for_tests() -> None:
    global _limiter_instance
    _limiter_instance = None
    _in_memory_limiter.reset()


def rate_limit_dependency(action: str, limit: int, window_seconds: int):
    """FastAPI dependency enforcing per-IP rate limits (Redis when configured, in-memory fallback)."""

    def _check(
        request: Request,
        settings: Settings = Depends(get_settings),
    ) -> None:
        forwarded = request.headers.get("x-forwarded-for", "").strip()
        client_ip = (
            forwarded.split(",")[0].strip()
            if forwarded
            else (request.client.host if request.client else "unknown")
        )
        key = f"rl:{action}:{client_ip}"
        limiter = get_rate_limiter(settings)
        if not limiter.check_and_increment(key, limit=limit, window_seconds=window_seconds):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please wait a moment and try again.",
            )

    return _check
