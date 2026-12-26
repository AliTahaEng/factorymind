"""Which backend answers, and what the result says about it."""
import io

import pytest
from PIL import Image

from inference_service.adapters.triton_adapter import TritonAdapter
from inference_service.config import Settings
from inference_service.container import ServiceContainer


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_a_stub_result_names_itself_a_stub():
    container = ServiceContainer(Settings(enable_triton=False, enable_kafka_consumer=False))
    result = await container.ensemble.run("img-1", _jpeg())
    assert result.model_version == "stub-adapter"


@pytest.mark.asyncio
async def test_an_unreachable_model_fails_instead_of_passing_the_part():
    container = ServiceContainer(
        Settings(enable_triton=True, enable_kafka_consumer=False, triton_host="127.0.0.1", triton_port=1)
    )
    assert isinstance(container._yolo, TritonAdapter)
    with pytest.raises(Exception):
        await container.ensemble.run("img-1", _jpeg())


@pytest.mark.asyncio
async def test_model_names_come_from_the_settings():
    container = ServiceContainer(
        Settings(enable_triton=False, enable_kafka_consumer=False, yolo_model_name="my_detector")
    )
    seen = []
    infer = container._yolo.infer

    async def record(model_input):
        seen.append(model_input.model_name)
        return await infer(model_input)

    container._yolo.infer = record
    await container.ensemble.run("img-1", _jpeg())
    assert seen == ["my_detector"]
