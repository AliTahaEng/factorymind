"""The processed-results record: one schema in every service, and every field reaches the table."""
import ast
import io
from datetime import datetime, timezone
from pathlib import Path

import fastavro

from api_service.services.result_ingestion_service import RESULT_SCHEMA, to_inspection

SERVICES = Path(__file__).resolve().parents[3]


def _schema(path: str, name: str) -> dict:
    """Read a schema literal without importing the other service."""
    for node in ast.parse((SERVICES / path).read_text()).body:
        if isinstance(node, ast.Assign) and node.targets[0].id == name:
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found in {path}")


def test_every_service_holds_the_same_schema():
    """Records are written without a schema id, so a drifting copy cannot be read."""
    reader = _schema("api-service/src/api_service/services/result_ingestion_service.py", "_RESULT_SCHEMA")
    writer = _schema("inference-service/src/inference_service/worker/consumer_worker.py", "_RESULT_SCHEMA")
    listed = _schema("camera-simulator/src/schemas.py", "PROCESSED_RESULT_SCHEMA")
    assert reader == writer == listed


def test_raw_inspection_schema_is_shared_too():
    writer = _schema("camera-simulator/src/schemas.py", "RAW_INSPECTION_SCHEMA")
    reader = _schema("inference-service/src/inference_service/worker/consumer_worker.py", "_RAW_SCHEMA")
    assert writer == reader


def test_a_record_keeps_its_camera_and_its_own_time():
    sent_at = datetime(2026, 3, 1, 8, 30, tzinfo=timezone.utc)
    buf = io.BytesIO()
    fastavro.schemaless_writer(buf, RESULT_SCHEMA, {
        "image_id": "img-1", "inspection_id": "ins-1", "camera_id": "camera-07",
        "defect_detected": True, "defect_type": "scratch", "confidence": 0.5, "anomaly_score": 0.25,
        "bounding_boxes": [{"x": 0.25, "y": 0.5, "w": 0.125, "h": 0.125, "label": "scratch", "confidence": 0.5}],
        "model_version": "stub-adapter", "processing_time_ms": 7,
        "timestamp": int(sent_at.timestamp() * 1000),
    })
    buf.seek(0)
    row = to_inspection(fastavro.schemaless_reader(buf, RESULT_SCHEMA))
    assert row.camera_id == "camera-07"
    assert row.inspected_at == sent_at
    assert row.bounding_boxes[0]["label"] == "scratch"
