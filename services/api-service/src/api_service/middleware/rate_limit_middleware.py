"""Redis-backed fixed-window rate limiter, per client address."""
import logging
import time
from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import redis.asyncio as aioredis

logger = logging.getLogger(__name__)
_EXEMPT = {"/health", "/ready", "/metrics"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, redis_url: str, max_requests: int = 120, window_seconds: int = 60):
        super().__init__(app)
        self._redis = aioredis.from_url(redis_url, decode_responses=True)
        self._max = max_requests
        self._window = window_seconds

    async def dispatch(self, request: Request, call_next):
        if request.url.path in _EXEMPT:
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        key = f"rate:{client_ip}:{int(time.time()) // self._window}"
        try:
            count = await self._redis.incr(key)
            if count == 1:
                await self._redis.expire(key, self._window * 2)
        except Exception as exc:
            logger.warning("Rate limit check failed (allowing): %s", exc)
            count = 0
        if count > self._max:
            # An HTTPException raised in a middleware would reach the client as a 500
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": f"Rate limit exceeded: {self._max} req/{self._window}s"},
            )
        return await call_next(request)
