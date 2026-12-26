"""Promoting a model version and going back."""
import pytest

from api_service.models.db_models import ModelVersion


@pytest.fixture
async def versions(container):
    async with container.session_factory() as session:
        session.add_all(ModelVersion(model_name="yolo", version=v) for v in ("1", "2", "3"))
        await session.commit()


@pytest.fixture
def act(client, sign_in):
    """Promote or roll back as an operator, then read who serves."""
    headers = {}

    async def _act(action: str, **params):
        headers.update(headers or await sign_in("operator"))
        response = await client.post(f"/api/v1/models/yolo/{action}", params=params, headers=headers)
        models = (await client.get("/api/v1/models", headers=headers)).json()
        return response.status_code, [m["version"] for m in models if m["status"] == "production"]
    return _act


@pytest.mark.asyncio
async def test_one_version_serves_at_a_time_and_rollback_brings_the_last_one_back(versions, act):
    assert await act("promote", version="1") == (200, ["1"])
    assert await act("promote", version="2") == (200, ["2"])
    assert await act("promote", version="3") == (200, ["3"])
    assert await act("rollback") == (200, ["2"])
    assert await act("rollback") == (200, ["1"])
    assert await act("rollback") == (409, ["1"])


@pytest.mark.asyncio
async def test_unknown_versions_are_a_404(versions, act):
    assert await act("promote", version="9") == (404, [])
    assert await act("rollback") == (404, [])


@pytest.mark.asyncio
async def test_a_viewer_may_not_promote(client, sign_in, versions):
    response = await client.post(
        "/api/v1/models/yolo/promote?version=1", headers=await sign_in("viewer")
    )
    assert response.status_code == 403
