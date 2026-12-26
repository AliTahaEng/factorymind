"""The consumer adapter against the mock broker that ships inside librdkafka."""
import asyncio

import pytest
from confluent_kafka import KafkaError, Producer
from prometheus_client import REGISTRY

from inference_service.adapters.kafka_consumer_adapter import KafkaConsumerAdapter


@pytest.fixture
def broker():
    """A producer that hosts a one-broker mock cluster for as long as it lives."""
    producer = Producer({"test.mock.num.brokers": "1", "bootstrap.servers": "unused"})
    address = next(iter(producer.list_topics(timeout=5).brokers.values()))
    yield producer, f"{address.host}:{address.port}"


@pytest.mark.asyncio
async def test_lag_counts_down_to_zero(broker):
    producer, address = broker
    for i in range(3):
        producer.produce("raw-inspections", value=str(i).encode(), partition=0)
    producer.flush(5)

    consumer = KafkaConsumerAdapter(address, "raw-inspections", "test-lag")
    await consumer.start()
    lags = []
    async with asyncio.timeout(20):
        async for _ in consumer.messages():
            lags.append(REGISTRY.get_sample_value(
                "kafka_consumer_lag", {"topic": "raw-inspections", "partition": "0"}
            ))
            if len(lags) == 3:
                break
    await consumer.stop()
    assert lags == [2, 1, 0]


@pytest.mark.asyncio
async def test_stopping_waits_for_the_poll_in_flight(broker):
    producer, address = broker
    consumer = KafkaConsumerAdapter(address, "raw-inspections", "test-stop")
    await consumer.start()
    reading = asyncio.create_task(anext(consumer.messages(), None))
    await asyncio.sleep(0.2)  # the poll is now waiting in its thread
    await consumer.stop()
    async with asyncio.timeout(5):
        assert await reading is None


class FlakyClient:
    """Reports one broker error, then delivers a message."""

    def __init__(self):
        self._polls = iter([FakeMessage(error=KafkaError(KafkaError.UNKNOWN_TOPIC_OR_PART)), FakeMessage()])

    def poll(self, timeout):
        return next(self._polls)

    def get_watermark_offsets(self, partition, cached):
        return 0, 1


class FakeMessage:
    def __init__(self, error=None):
        self.error = lambda: error
        self.key = lambda: None
        self.value = lambda: b"frame"
        self.topic = lambda: "raw-inspections"
        self.partition = lambda: 0
        self.offset = lambda: 0


@pytest.mark.asyncio
async def test_a_broker_error_does_not_end_the_stream():
    consumer = KafkaConsumerAdapter("unused:9092", "raw-inspections", "test-errors")
    consumer._consumer = FlakyClient()
    consumer._running = True
    message = await anext(consumer.messages())
    assert message.value == b"frame"
