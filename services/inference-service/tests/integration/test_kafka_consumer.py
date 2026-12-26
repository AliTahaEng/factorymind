"""The consumer adapter against the mock broker that ships inside librdkafka."""
import asyncio

import pytest
from confluent_kafka import Producer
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
