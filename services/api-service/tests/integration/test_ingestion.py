"""Results on their way from Kafka into the table: none lost, none twice."""
import asyncio
import io

import fastavro
import pytest
from sqlalchemy import select

from api_service.models.db_models import Inspection
from api_service.services.result_ingestion_service import RESULT_SCHEMA, ResultIngestionService


def _result(inspection_id: str) -> bytes:
    buf = io.BytesIO()
    fastavro.schemaless_writer(buf, RESULT_SCHEMA, {
        "image_id": "img-1", "inspection_id": inspection_id, "camera_id": "camera-07",
        "defect_detected": False, "defect_type": None, "confidence": 0.5, "anomaly_score": 0.25,
        "bounding_boxes": [], "model_version": "stub-adapter", "processing_time_ms": 7, "timestamp": 0,
    })
    return buf.getvalue()


@pytest.fixture
def send(broker):
    def _send(*values: bytes) -> None:
        for value in values:
            broker.produce("processed-results", value=value, partition=0)
        broker.flush(5)
    return _send


class Database:
    """The sessions of the container, and a switch for an outage."""

    def __init__(self, session_factory):
        self._session_factory = session_factory
        self.is_away = False
        self.refusals = 0

    def __call__(self):
        if self.is_away:
            self.refusals += 1
            raise ConnectionRefusedError("the database is restarting")
        return self._session_factory()

    async def stored(self) -> list[str]:
        async with self._session_factory() as session:
            return list(await session.scalars(select(Inspection.inspection_id).order_by(Inspection.id)))


@pytest.fixture
def database(container):
    return Database(container.session_factory)


@pytest.fixture
async def start(container, broker, database):
    """Start the ingestion, as often as the test likes: always the same consumer group."""
    started = []

    async def _start() -> ResultIngestionService:
        service = ResultIngestionService(
            container.settings.kafka_bootstrap_servers, "processed-results", "api-service", database
        )
        # The mock broker gives a partition on only when the member that left has timed out
        service._config["session.timeout.ms"] = 6000
        started.append(service)
        await service.start()
        return service

    yield _start
    for service in started:
        await service.stop()


async def _until(condition) -> None:
    async with asyncio.timeout(20):
        while not await condition():
            await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_an_outage_of_the_database_loses_no_result(send, start, database):
    send(_result("ins-1"), _result("ins-2"), _result("ins-3"))
    database.is_away = True
    await start()

    async def was_refused_twice():
        return database.refusals >= 2
    await _until(was_refused_twice)
    database.is_away = False

    async def has_all():
        return await database.stored() == ["ins-1", "ins-2", "ins-3"]
    await _until(has_all)


@pytest.mark.asyncio
async def test_a_result_in_hand_when_the_service_stops_comes_again(send, start, database):
    send(_result("ins-1"))
    database.is_away = True
    service = await start()

    async def was_refused():
        return database.refusals >= 1
    await _until(was_refused)
    await service.stop()
    database.is_away = False
    await start()

    async def has_it():
        return await database.stored() == ["ins-1"]
    await _until(has_it)


@pytest.mark.asyncio
async def test_a_result_that_comes_twice_is_stored_once(send, start, database):
    send(_result("ins-1"), _result("ins-1"), _result("ins-2"))
    await start()

    async def has_the_last():
        return "ins-2" in await database.stored()
    await _until(has_the_last)
    assert await database.stored() == ["ins-1", "ins-2"]


@pytest.mark.asyncio
async def test_an_unreadable_message_does_not_hold_up_the_next(send, start, database):
    send(b"not avro", _result("ins-1"))
    await start()

    async def has_the_next():
        return await database.stored() == ["ins-1"]
    await _until(has_the_next)


@pytest.mark.asyncio
async def test_a_row_the_database_will_never_take_does_not_hold_up_the_next(send, start, database, container):
    if container._engine.dialect.name != "postgresql":
        pytest.skip("SQLite takes any text: set TEST_DATABASE_URL")
    send(_result("ins-\0"), _result("i" * 65), _result("ins-1"))
    await start()

    async def has_the_next():
        return await database.stored() == ["ins-1"]
    await _until(has_the_next)
