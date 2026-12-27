"""Which backend answers, and what the result says about it."""
import io
import sys
import time
from types import ModuleType, SimpleNamespace

import numpy as np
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


@pytest.fixture
def triton(monkeypatch):
    """A Triton client that answers every model with the scores and the delay set here."""
    server = SimpleNamespace(scores={}, delay=0.0)

    class Client:
        def __init__(self, url, verbose):
            pass

        def infer(self, model_name, inputs, outputs):
            time.sleep(server.delay)
            answer = np.array([[server.scores.get(model_name, 0.0)]], dtype=np.float32)
            return SimpleNamespace(as_numpy=lambda name: answer)

    grpc = ModuleType("tritonclient.grpc")
    grpc.InferenceServerClient = Client
    grpc.InferInput = lambda *args: SimpleNamespace(set_data_from_numpy=lambda data: None)
    grpc.InferRequestedOutput = lambda name: name
    package = ModuleType("tritonclient")
    package.grpc = grpc
    monkeypatch.setitem(sys.modules, "tritonclient", package)
    monkeypatch.setitem(sys.modules, "tritonclient.grpc", grpc)
    return server


@pytest.mark.asyncio
@pytest.mark.parametrize("model, score, defect_type", [
    ("yolov8_defect", 0.45, "defect"),
    ("yolov8_defect", 0.2, None),
    ("vit_classifier", 0.55, "classification_defect"),
    ("vit_classifier", 0.45, None),
    ("efficientad_anomaly", 0.55, "anomaly"),
])
async def test_the_configured_threshold_decides_what_a_served_score_means(triton, model, score, defect_type):
    triton.scores[model] = score
    container = ServiceContainer(Settings(
        enable_triton=True, enable_kafka_consumer=False,
        yolo_confidence_threshold=0.25, vit_defect_threshold=0.5, anomaly_threshold=0.5,
    ))
    result = await container.ensemble.run("img-1", _jpeg())
    assert (result.defect_detected, result.defect_type) == (defect_type is not None, defect_type)


@pytest.mark.asyncio
async def test_the_three_models_are_asked_side_by_side(triton):
    triton.delay = 0.3
    container = ServiceContainer(Settings(enable_triton=True, enable_kafka_consumer=False))
    start = time.perf_counter()
    await container.ensemble.run("img-1", _jpeg())
    assert time.perf_counter() - start < 0.6


@pytest.mark.asyncio
async def test_a_part_the_stub_calls_good_stays_under_every_threshold():
    container = ServiceContainer(Settings(enable_triton=False, enable_kafka_consumer=False))
    for backend in (container._yolo, container._vit, container._anomaly):
        backend._defect_probability = 0.0
    results = [await container.ensemble.run("img-1", _jpeg()) for _ in range(50)]
    assert not any(result.defect_detected for result in results)
