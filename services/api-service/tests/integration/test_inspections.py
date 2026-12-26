"""Listing, counting and searching inspections."""
from datetime import datetime, timedelta, timezone

import pytest

from api_service.models.db_models import Inspection

NOW = datetime(2026, 3, 1, 12, 0, tzinfo=timezone.utc)


def _inspection(n: int, **values) -> Inspection:
    return Inspection(**{
        "inspection_id": f"ins-{n:03d}", "image_id": f"img-{n:03d}", "camera_id": "camera-01",
        "is_defective": False, "bounding_boxes": [], "processing_time_ms": 10,
        "inspected_at": NOW - timedelta(seconds=n), **values,
    })


@pytest.fixture
def add(container):
    async def _add(*rows: Inspection) -> None:
        async with container.session_factory() as session:
            session.add_all(rows)
            await session.commit()
    return _add


@pytest.mark.asyncio
async def test_total_counts_every_row_and_not_the_page(client, sign_in, add):
    await add(*(_inspection(n) for n in range(25)))
    headers = await sign_in("viewer")

    page = (await client.get("/api/v1/inspections?page=3&page_size=10", headers=headers)).json()

    assert page["total"] == 25
    assert [i["inspection_id"] for i in page["items"]] == [f"ins-{n:03d}" for n in range(20, 25)]


@pytest.mark.asyncio
@pytest.mark.parametrize("search, found", [
    ("CAMERA-07", ["ins-001"]),
    ("scratch", ["ins-002"]),
    ("img-003", ["ins-003"]),
    ("ins-00", ["ins-000", "ins-001", "ins-002", "ins-003"]),
    ("%", []),
])
async def test_search_matches_id_camera_and_defect_type(client, sign_in, add, search, found):
    await add(
        _inspection(0), _inspection(1, camera_id="camera-07"),
        _inspection(2, classification_label="scratch"), _inspection(3),
    )
    response = await client.get(
        "/api/v1/inspections", params={"search": search}, headers=await sign_in("viewer")
    )
    assert [i["inspection_id"] for i in response.json()["items"]] == found
    assert response.json()["total"] == len(found)


@pytest.mark.asyncio
async def test_inspections_need_a_token(client):
    assert (await client.get("/api/v1/inspections")).status_code == 401
