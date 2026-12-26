"""Every metric the dashboards and alerts read must move when the service works."""
import asyncio
import io
import time

import fastavro
import pytest
from confluent_kafka import Producer
from prometheus_client import REGISTRY
from sqlalchemy import select

from api_service.models.db_models import Inspection
from api_service.services.result_ingestion_service import RESULT_SCHEMA, ResultIngestionService


def _value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


@pytest.mark.asyncio
async def test_requests_are_counted_by_route_and_not_by_path(client, sign_in):
    headers = await sign_in("viewer")
    labels = {"method": "GET", "endpoint": "/api/v1/inspections/{inspection_id}", "status_code": "404"}
    before = _value("http_requests_total", **labels)
    for unknown in ("a", "b"):
        await client.get(f"/api/v1/inspections/{unknown}", headers=headers)
    assert _value("http_requests_total", **labels) == before + 2
    assert _value("http_request_duration_seconds_count", **labels) == before + 2


@pytest.mark.asyncio
async def test_sign_ins_and_queries_are_counted(client, sign_in):
    await sign_in("viewer", password="correct-horse")
    before = [_value("auth_events_total", event_type=e) for e in ("login", "login_failed")]
    queries = _value("db_query_duration_seconds_count", operation="select")
    for password in ("correct-horse", "wrong"):
        await client.post("/api/v1/auth/login", json={"username": "viewer", "password": password})
    after = [_value("auth_events_total", event_type=e) for e in ("login", "login_failed")]
    assert after == [count + 1 for count in before]
    assert _value("db_query_duration_seconds_count", operation="select") == queries + 2


@pytest.mark.asyncio
async def test_a_result_from_kafka_becomes_a_row_and_a_count(container):
    producer = Producer({"test.mock.num.brokers": "1", "bootstrap.servers": "unused"})
    address = next(iter(producer.list_topics(timeout=5).brokers.values()))
    buf = io.BytesIO()
    fastavro.schemaless_writer(buf, RESULT_SCHEMA, {
        "image_id": "img-1", "inspection_id": "ins-1", "camera_id": "camera-07",
        "defect_detected": True, "defect_type": "scratch", "confidence": 0.5, "anomaly_score": 0.25,
        "bounding_boxes": [], "model_version": "stub-adapter", "processing_time_ms": 7,
        "timestamp": int(time.time() * 1000),
    })
    producer.produce("processed-results", value=b"not avro", partition=0)
    producer.produce("processed-results", value=buf.getvalue(), partition=0)
    producer.flush(5)
    before = [_value("inspections_ingested_total", result=r) for r in ("defect", "error")]

    ingestion = ResultIngestionService(
        f"{address.host}:{address.port}", "processed-results", "test", container.session_factory
    )
    await ingestion.start()
    async with asyncio.timeout(20):
        while _value("inspections_ingested_total", result="defect") == before[0]:
            await asyncio.sleep(0.1)
    await ingestion.stop()

    assert _value("inspections_ingested_total", result="error") == before[1] + 1
    async with container.session_factory() as session:
        [row] = (await session.execute(select(Inspection))).scalars()
    assert (row.inspection_id, row.camera_id) == ("ins-1", "camera-07")
