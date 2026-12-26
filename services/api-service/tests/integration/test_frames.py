"""The inspected frame, read from S3 and served behind the sign-in."""
import io

import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from api_service.models.db_models import Inspection

JPEG = b"\xff\xd8 a frame \xff\xd9"
KEY = {"Bucket": "factorymind-raw-dev", "Key": "frames/img-1.jpg"}


@pytest.fixture
async def s3(container):
    async with container.session_factory() as session:
        session.add(Inspection(
            inspection_id="ins-1", image_id="img-1", camera_id="camera-01", is_defective=False,
            bounding_boxes=[], processing_time_ms=1,
        ))
        await session.commit()
    with Stubber(container.frames._client) as stub:
        yield stub


@pytest.mark.asyncio
async def test_the_frame_of_an_inspection(client, sign_in, s3):
    s3.add_response("get_object", {"Body": StreamingBody(io.BytesIO(JPEG), len(JPEG))}, KEY)
    response = await client.get("/api/v1/inspections/ins-1/frame", headers=await sign_in("viewer"))
    assert (response.status_code, response.headers["content-type"]) == (200, "image/jpeg")
    assert response.content == JPEG


@pytest.mark.asyncio
async def test_a_frame_that_was_not_kept_is_a_404(client, sign_in, s3):
    s3.add_client_error("get_object", "NoSuchKey", expected_params=KEY)
    response = await client.get("/api/v1/inspections/ins-1/frame", headers=await sign_in("viewer"))
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_a_frame_needs_a_token(client, s3):
    assert (await client.get("/api/v1/inspections/ins-1/frame")).status_code == 401
