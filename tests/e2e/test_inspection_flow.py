"""
E2E test of the whole pipeline: camera -> Kafka -> inference -> Kafka -> API -> database and S3.
Needs the camera simulator (`make simulate`).
"""
import asyncio
import uuid

import httpx
import pytest

from conftest import API_BASE_URL


@pytest.fixture
async def authed_client(auth_headers: dict) -> httpx.AsyncClient:
    """Per-test client pre-loaded with admin auth headers."""
    async with httpx.AsyncClient(base_url=API_BASE_URL, headers=auth_headers, timeout=30.0) as client:
        yield client


async def _total(client: httpx.AsyncClient) -> int:
    response = await client.get("/api/v1/inspections", params={"page_size": 1})
    assert response.status_code == 200, response.text
    return response.json()["total"]


async def test_a_frame_from_the_camera_becomes_an_inspection_with_its_picture(authed_client: httpx.AsyncClient):
    before = await _total(authed_client)
    for _ in range(30):
        await asyncio.sleep(1)
        if await _total(authed_client) > before:
            break
    else:
        pytest.fail("No new inspection within 30 s: is the camera simulator running (`make simulate`)?")

    newest = (await authed_client.get("/api/v1/inspections", params={"page_size": 1})).json()["items"][0]
    assert newest["camera_id"].startswith("camera-")

    by_id = await authed_client.get(f"/api/v1/inspections/{newest['inspection_id']}")
    assert by_id.json() == newest

    frame = await authed_client.get(f"/api/v1/inspections/{newest['inspection_id']}/frame")
    assert frame.status_code == 200, frame.text
    assert frame.content.startswith(b"\xff\xd8"), "The frame is not a JPEG"


async def test_an_unknown_inspection_is_not_found(authed_client: httpx.AsyncClient):
    response = await authed_client.get(f"/api/v1/inspections/{uuid.uuid4()}")
    assert response.status_code == 404
