"""Records every state-changing request in the audit_logs table."""
import logging
import time
import uuid

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from api_service.container import get_container
from api_service.models.db_models import AuditLog

logger = logging.getLogger(__name__)
_AUDITED = {"POST", "PUT", "PATCH", "DELETE"}


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method not in _AUDITED:
            return await call_next(request)
        start = time.perf_counter()
        response = await call_next(request)
        entry = AuditLog(
            id=str(uuid.uuid4()),
            method=request.method,
            path=request.url.path[:512],
            query=request.url.query[:1024] or None,
            status_code=response.status_code,
            user_id=getattr(request.state, "user_id", None),
            ip_address=request.client.host if request.client else None,
            user_agent=(request.headers.get("user-agent") or "")[:512] or None,
            duration_ms=int((time.perf_counter() - start) * 1000),
        )
        try:
            async with get_container().session_factory() as session:
                session.add(entry)
                await session.commit()
        except Exception as exc:
            logger.error("Audit entry not written for %s %s: %s", request.method, request.url.path, exc)
        return response
