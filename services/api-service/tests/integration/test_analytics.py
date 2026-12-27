"""The figures of the dashboard, counted by the database."""
from datetime import datetime, timedelta, timezone

import pytest

from api_service.models.db_models import Inspection


def _inspection(n: int, at: datetime, **values) -> Inspection:
    return Inspection(**{
        "inspection_id": f"ins-{n:03d}", "image_id": f"img-{n:03d}", "camera_id": f"camera-{n % 3}",
        "is_defective": n % 10 == 0, "bounding_boxes": [], "processing_time_ms": 10 + n % 2,
        "inspected_at": at, **values,
    })


@pytest.fixture
def add(container):
    async def _add(*rows: Inspection) -> None:
        async with container.session_factory() as session:
            session.add_all(rows)
            await session.commit()
    return _add


@pytest.mark.asyncio
async def test_summary_counts_past_one_hundred_and_only_since_the_given_time(client, sign_in, add):
    midnight = datetime(2026, 3, 1, tzinfo=timezone(timedelta(hours=3)))
    stored = midnight.astimezone(timezone.utc)  # as the ingestion writes it; SQLite keeps no offset
    await add(
        *(_inspection(n, stored + timedelta(seconds=n)) for n in range(150)),
        _inspection(500, stored - timedelta(seconds=1), camera_id="yesterday"),
    )
    response = await client.get(
        "/api/v1/analytics/summary", params={"since": midnight.isoformat()}, headers=await sign_in("viewer")
    )
    summary = response.json()
    assert summary.pop("since")
    assert summary == {"inspections": 150, "defects": 15, "active_cameras": 3, "avg_processing_time_ms": 10.5}


@pytest.mark.asyncio
async def test_an_empty_day_is_zero_and_has_no_average(client, sign_in):
    response = await client.get(
        "/api/v1/analytics/summary?since=2026-03-01T00:00:00Z", headers=await sign_in("viewer")
    )
    assert response.json()["inspections"] == response.json()["defects"] == 0
    assert response.json()["avg_processing_time_ms"] is None


@pytest.mark.asyncio
async def test_defect_rates_run_from_the_oldest_hour_to_the_newest(client, container, sign_in, add):
    if container._engine.dialect.name != "postgresql":
        pytest.skip("date_trunc needs Postgres: set TEST_DATABASE_URL")
    now = datetime.now(timezone.utc)
    await add(*(
        _inspection(n, now - timedelta(hours=n), is_defective=n == 0) for n in range(3)
    ))
    points = (await client.get("/api/v1/analytics/defect-rates", headers=await sign_in("viewer"))).json()["data"]
    assert [p["defect_rate_pct"] for p in points] == [0, 0, 100]
