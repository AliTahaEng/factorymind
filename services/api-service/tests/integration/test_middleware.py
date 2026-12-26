"""The middlewares as the application mounts them."""
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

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


@pytest.mark.asyncio
async def test_too_many_requests_get_a_429():
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, redis_url="redis://unused", max_requests=2)

    @app.get("/x")
    async def x():
        return {}

    counter = AsyncMock()
    counter.incr.side_effect = [1, 2, 3]
    app.middleware_stack = app.build_middleware_stack()
    limiter = app.middleware_stack
    while not isinstance(limiter, RateLimitMiddleware):
        limiter = limiter.app
    limiter._redis = counter

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        codes = [(await ac.get("/x")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
