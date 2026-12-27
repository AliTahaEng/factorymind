"""The middlewares as the application mounts them."""
from collections import Counter
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api_service.main import create_app
from api_service.middleware import RateLimitMiddleware
from api_service.models.db_models import AuditLog


@pytest.mark.asyncio
async def test_every_response_carries_the_security_headers(client):
    response = await client.get("/health")
    assert response.headers["x-frame-options"] == "DENY"
    assert "content-security-policy" in response.headers


@pytest.mark.asyncio
async def test_the_docs_page_may_load_its_assets(client):
    assert "content-security-policy" not in (await client.get("/docs")).headers


@pytest.mark.asyncio
@pytest.mark.parametrize("origin, allowed", [
    ("http://localhost:3002", "http://localhost:3002"),
    ("https://evil.example", None),
])
async def test_only_the_configured_origins_are_allowed(client, origin, allowed):
    response = await client.get("/health", headers={"Origin": origin})
    assert response.headers.get("access-control-allow-origin") == allowed


@pytest.mark.asyncio
async def test_a_change_is_written_to_the_audit_log(client, container, sign_in):
    headers = await sign_in("operator")
    await client.get("/api/v1/auth/me", headers=headers)
    await client.post("/api/v1/auth/logout", headers=headers)

    async with container.session_factory() as session:
        [entry] = (await session.execute(select(AuditLog))).scalars()
    assert (entry.method, entry.path, entry.status_code) == ("POST", "/api/v1/auth/logout", 204)
    assert entry.user_id


def _count_in_memory(app: FastAPI) -> None:
    """Give the mounted limiter a dictionary for a Redis."""
    counts = Counter()

    async def incr(key):
        counts[key] += 1
        return counts[key]

    app.middleware_stack = app.build_middleware_stack()
    limiter = app.middleware_stack
    while not isinstance(limiter, RateLimitMiddleware):
        limiter = limiter.app
    limiter._redis = AsyncMock(incr=incr)
    limiter._max = 2


@pytest.mark.asyncio
async def test_too_many_requests_get_a_429_and_can_still_sign_in(container):
    app = create_app()
    _count_in_memory(app)
    wrong = {"username": "nobody", "password": "wrong"}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        codes = [(await ac.get("/api/v1/auth/me")).status_code for _ in range(3)]
        logins = [(await ac.post("/api/v1/auth/login", json=wrong)).status_code for _ in range(3)]
    assert codes == [401, 401, 429]
    assert logins == [401, 401, 429]
