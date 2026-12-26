"""Request ID, access log line and HTTP metrics."""
import time
import uuid
import logging
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from api_service.metrics import HTTP_REQUEST_DURATION, HTTP_REQUESTS_TOTAL

logger = logging.getLogger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            self._record(request, 500, time.perf_counter() - start)
            raise
        elapsed = (time.perf_counter() - start) * 1000
        self._record(request, response.status_code, elapsed / 1000)
        logger.info(
            "%s %s %d %.1fms",
            request.method, request.url.path, response.status_code, elapsed
        )
        response.headers["X-Request-ID"] = request_id
        return response

    @staticmethod
    def _record(request: Request, status_code: int, seconds: float) -> None:
        # The route's template, not the path: one series per endpoint, not per inspection
        route = request.scope.get("route")
        labels = (request.method, route.path if route else "unmatched", str(status_code))
        HTTP_REQUESTS_TOTAL.labels(*labels).inc()
        HTTP_REQUEST_DURATION.labels(*labels).observe(seconds)
