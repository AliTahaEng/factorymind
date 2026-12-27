"""Background Kafka consumer that writes processed-results to PostgreSQL.

At least once from Kafka, once in the table: an offset is released only after its row is
written, and a result that comes a second time is recognised by its inspection_id.
"""
import asyncio
import io
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import fastavro
from confluent_kafka import Consumer, KafkaError, KafkaException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from api_service.metrics import INSPECTIONS_INGESTED
from api_service.models.db_models import Inspection

logger = logging.getLogger(__name__)

_FIRST_RETRY_SECONDS = 0.5
_LONGEST_RETRY_SECONDS = 30.0

_RESULT_SCHEMA = {
    "type": "record", "name": "ProcessedResult", "namespace": "com.factorymind",
    "fields": [
        {"name": "image_id", "type": "string"},
        {"name": "inspection_id", "type": "string"},
        {"name": "camera_id", "type": "string"},
        {"name": "defect_detected", "type": "boolean"},
        {"name": "defect_type", "type": ["null", "string"], "default": None},
        {"name": "confidence", "type": "float"},
        {"name": "anomaly_score", "type": "float"},
        {"name": "bounding_boxes", "type": {"type": "array", "items": {
            "type": "record", "name": "BoundingBox", "fields": [
                {"name": "x", "type": "float"}, {"name": "y", "type": "float"},
                {"name": "w", "type": "float"}, {"name": "h", "type": "float"},
                {"name": "label", "type": "string"}, {"name": "confidence", "type": "float"},
            ]
        }}},
        {"name": "model_version", "type": "string"},
        {"name": "processing_time_ms", "type": "int"},
        {"name": "timestamp", "type": "long"},
    ],
}
RESULT_SCHEMA = fastavro.parse_schema(_RESULT_SCHEMA)


def to_inspection(record: dict) -> Inspection:
    """One processed-results record as a row of the inspections table."""
    return Inspection(
        inspection_id=record["inspection_id"],
        image_id=record["image_id"],
        camera_id=record["camera_id"],
        is_defective=record["defect_detected"],
        defect_score=record["confidence"],
        anomaly_score=record["anomaly_score"],
        classification_label=record.get("defect_type"),
        bounding_boxes=record.get("bounding_boxes", []),
        processing_time_ms=record["processing_time_ms"],
        model_version=record["model_version"],
        inspected_at=datetime.fromtimestamp(record["timestamp"] / 1000, tz=timezone.utc),
    )


def _is_refused(exc: Exception) -> bool:
    """PostgreSQL will never take this row: SQLSTATE class 22, data exception."""
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    return bool(sqlstate) and sqlstate.startswith("22")


class ResultIngestionService:
    def __init__(self, bootstrap_servers: str, topic: str, group_id: str, session_factory: async_sessionmaker):
        self._config = {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "auto.offset.reset": "earliest",
            # Committed in the background and on close, but only what _consume_loop has stored
            "enable.auto.commit": True,
            "enable.auto.offset.store": False,
        }
        self._topic = topic
        self._session_factory = session_factory
        self._task: asyncio.Task | None = None
        self._consumer: Consumer | None = None
        # One thread for the consumer: close() then waits for the poll in flight
        self._kafka = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ingestion")

    async def start(self) -> None:
        self._consumer = Consumer(self._config)
        self._consumer.subscribe([self._topic])
        self._task = asyncio.create_task(self._consume_loop())
        logger.info("ResultIngestionService started consuming %s", self._topic)

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
        if self._consumer:
            await asyncio.get_running_loop().run_in_executor(self._kafka, self._consumer.close)

    async def _consume_loop(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            msg = await loop.run_in_executor(self._kafka, self._consumer.poll, 1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                logger.error("Kafka error: %s", msg.error())
                continue
            try:
                record = fastavro.schemaless_reader(io.BytesIO(msg.value()), RESULT_SCHEMA)
                if await self._save(record):
                    INSPECTIONS_INGESTED.labels("defect" if record["defect_detected"] else "ok").inc()
            except Exception as exc:
                # The message itself is at fault: another try would end the same way
                INSPECTIONS_INGESTED.labels("error").inc()
                logger.error("Error ingesting result: %s", exc, exc_info=True)
            try:
                self._consumer.store_offsets(message=msg)
            except KafkaException as exc:
                logger.warning("The partition has moved, the result will come again: %s", exc)

    async def _save(self, record: dict) -> bool:
        """Write the row, waiting for a database that is away; False if it was there already."""
        delay = _FIRST_RETRY_SECONDS
        while True:
            row = to_inspection(record)
            try:
                async with self._session_factory() as session:
                    session.add(row)
                    await session.commit()
                return True
            except IntegrityError:
                logger.info("Result %s was stored before", record["inspection_id"])
                return False
            except Exception as exc:
                if _is_refused(exc):
                    raise
                logger.warning("Result %s not stored, next try in %.1f s: %s", record["inspection_id"], delay, exc)
            await asyncio.sleep(delay)
            delay = min(delay * 2, _LONGEST_RETRY_SECONDS)
