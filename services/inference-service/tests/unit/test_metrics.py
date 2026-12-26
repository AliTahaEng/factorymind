"""Every metric the dashboards read must move when the service works."""
import io
from unittest.mock import AsyncMock

import fastavro
import pytest
from PIL import Image
from prometheus_client import REGISTRY

from inference_service.adapters.fake_triton_adapter import FakeTritonAdapter
from inference_service.interfaces.i_message_consumer import ConsumedMessage
from inference_service.interfaces.i_model_backend import IModelBackend
from inference_service.services.ensemble_service import EnsembleInferenceService
from inference_service.worker import consumer_worker
from inference_service.worker.consumer_worker import ConsumerWorker

MODELS = ("yolov8_defect", "vit_classifier", "efficientad_anomaly", "ensemble")


def _value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(50, 100, 150)).save(buf, format="JPEG")
    return buf.getvalue()


def _ensemble(backend: IModelBackend) -> EnsembleInferenceService:
    return EnsembleInferenceService(yolo_backend=backend, vit_backend=backend, anomaly_backend=backend)


class BrokenBackend(FakeTritonAdapter):
    async def infer(self, model_input):
        raise RuntimeError("model server is down")


@pytest.mark.asyncio
async def test_each_inference_is_counted_and_timed_per_model():
    before = {
        m: (
            _value("inference_requests_total", model_name=m, result="defect"),
            _value("inference_latency_seconds_count", model_name=m),
        )
        for m in MODELS
    }
    scratches = _value("defect_detections_total", defect_type="scratch")

    await _ensemble(FakeTritonAdapter(defect_probability=1.0)).run("img-1", _jpeg())

    for model, (requests, timings) in before.items():
        assert _value("inference_requests_total", model_name=model, result="defect") == requests + 1
        assert _value("inference_latency_seconds_count", model_name=model) == timings + 1
    assert _value("defect_detections_total", defect_type="scratch") == scratches + 1
    assert _value("inference_active_connections") == 0


@pytest.mark.asyncio
async def test_a_failed_inference_is_counted_as_an_error():
    before = _value("inference_requests_total", model_name="ensemble", result="error")
    with pytest.raises(RuntimeError):
        await _ensemble(BrokenBackend()).run("img-1", _jpeg())
    assert _value("inference_requests_total", model_name="ensemble", result="error") == before + 1


class OneMessage:
    def __init__(self, value: bytes):
        self._value = value

    async def messages(self):
        yield ConsumedMessage(key=None, value=self._value, topic="raw-inspections", partition=0, offset=0)


class Published:
    def __init__(self):
        self.sent = []

    async def publish(self, topic, key, value):
        self.sent.append((topic, key, value))


def _raw_message() -> bytes:
    buf = io.BytesIO()
    fastavro.schemaless_writer(buf, consumer_worker._PARSED_RAW_SCHEMA, {
        "image_id": "img-1", "camera_id": "camera-07", "product_category": "bottle",
        "image_bytes": _jpeg(), "timestamp": 0,
    })
    return buf.getvalue()


@pytest.mark.asyncio
@pytest.mark.parametrize("value, status", [(_raw_message(), "ok"), (b"not avro", "error")])
async def test_kafka_messages_are_counted_by_outcome(value, status):
    before = _value("kafka_messages_processed_total", topic="raw-inspections", status=status)
    worker = ConsumerWorker(
        consumer=OneMessage(value), publisher=Published(),
        ensemble=_ensemble(FakeTritonAdapter()), output_topic="processed-results", frames=AsyncMock(),
    )
    worker._running = True
    await worker._process_loop()
    assert _value("kafka_messages_processed_total", topic="raw-inspections", status=status) == before + 1
