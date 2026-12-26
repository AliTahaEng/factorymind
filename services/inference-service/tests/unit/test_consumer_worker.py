"""Raw frame in, stored frame and result out."""
import io

import fastavro
import pytest
from PIL import Image

from inference_service.adapters.fake_triton_adapter import FakeTritonAdapter
from inference_service.interfaces.i_message_consumer import ConsumedMessage
from inference_service.services.ensemble_service import EnsembleInferenceService
from inference_service.worker import consumer_worker
from inference_service.worker.consumer_worker import ConsumerWorker


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(50, 100, 150)).save(buf, format="JPEG")
    return buf.getvalue()


class OneFrame:
    def __init__(self, image_bytes: bytes):
        self._image_bytes = image_bytes

    async def messages(self):
        buf = io.BytesIO()
        fastavro.schemaless_writer(buf, consumer_worker._PARSED_RAW_SCHEMA, {
            "image_id": "img-1", "camera_id": "camera-07", "product_category": "bottle",
            "image_bytes": self._image_bytes, "timestamp": 0,
        })
        yield ConsumedMessage(key=None, value=buf.getvalue(), topic="raw-inspections", partition=0, offset=0)


class Outbox:
    def __init__(self):
        self.records = []

    async def publish(self, topic, key, value):
        self.records.append(fastavro.schemaless_reader(io.BytesIO(value), consumer_worker._PARSED_RESULT_SCHEMA))


class Frames(dict):
    async def save(self, image_id, image_bytes):
        self[image_id] = image_bytes


class NoBucket:
    async def save(self, image_id, image_bytes):
        raise ConnectionError("no bucket")


async def _run(frames, image_bytes) -> list[dict]:
    backend = FakeTritonAdapter()
    outbox = Outbox()
    worker = ConsumerWorker(
        consumer=OneFrame(image_bytes), publisher=outbox,
        ensemble=EnsembleInferenceService(backend, backend, backend),
        output_topic="processed-results", frames=frames,
    )
    worker._running = True
    await worker._process_loop()
    return outbox.records


@pytest.mark.asyncio
async def test_the_inspected_frame_is_stored_under_its_image_id():
    frames, image = Frames(), _jpeg()
    [record] = await _run(frames, image)
    assert frames == {"img-1": image}
    assert (record["image_id"], record["camera_id"]) == ("img-1", "camera-07")


@pytest.mark.asyncio
async def test_a_store_that_is_down_does_not_lose_the_result():
    [record] = await _run(NoBucket(), _jpeg())
    assert record["image_id"] == "img-1"
