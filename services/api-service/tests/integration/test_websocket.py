"""The live feed: who may listen, what is sent, and that it ends with the client."""
import asyncio
import io
import threading
import time

import fastavro
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from api_service.api.v1 import websocket as live_feed_module
from api_service.main import create_app
from api_service.services.result_ingestion_service import RESULT_SCHEMA


@pytest.fixture
def consumers(monkeypatch):
    """The Kafka consumers the feed opened, and whether each was closed."""
    opened = []

    class Tracked(live_feed_module.Consumer):
        closed = False

        def __init__(self, config):
            super().__init__(config)
            opened.append(self)

        def close(self):
            super().close()
            self.closed = True

    monkeypatch.setattr(live_feed_module, "Consumer", Tracked)
    return opened


def _result(inspection_id: str) -> bytes:
    buf = io.BytesIO()
    fastavro.schemaless_writer(buf, RESULT_SCHEMA, {
        "image_id": "img-1", "inspection_id": inspection_id, "camera_id": "camera-07",
        "defect_detected": False, "defect_type": None, "confidence": 0.5, "anomaly_score": 0.25,
        "bounding_boxes": [], "model_version": "stub-adapter", "processing_time_ms": 7, "timestamp": 0,
    })
    return buf.getvalue()


def _tokens(container) -> dict[str, list[str] | None]:
    auth = container.auth_service
    return {
        "none": None,
        "forged": ["bearer", "not.a.token"],
        "refresh": ["bearer", auth.create_refresh_token("user-1")],
        "bare": [auth.create_access_token("user-1", "viewer")[0]],
    }


@pytest.mark.parametrize("offer", ["none", "forged", "refresh", "bare"])
def test_the_feed_refuses_a_client_without_a_valid_token(container, consumers, offer):
    with pytest.raises(WebSocketDisconnect) as refused:
        with TestClient(create_app()).websocket_connect("/ws/live-feed", _tokens(container)[offer]):
            pass
    assert refused.value.code == 1008
    assert consumers == []


@pytest.fixture
def stream(broker):
    """Results that keep coming, as from a running line."""
    broker.produce("processed-results", value=_result("before"), partition=0)  # creates the topic
    broker.flush(5)
    stop = threading.Event()

    def produce():
        while not stop.wait(0.2):
            broker.produce("processed-results", value=_result("ins-9"), partition=0)
            broker.poll(0)

    thread = threading.Thread(target=produce)
    thread.start()
    yield
    stop.set()
    thread.join()


def test_a_signed_in_client_receives_results_and_leaving_ends_the_feed(container, stream, consumers):
    token, _ = container.auth_service.create_access_token("user-1", "viewer")
    with TestClient(create_app()).websocket_connect("/ws/live-feed", ["bearer", token]) as feed:
        assert feed.accepted_subprotocol == "bearer"
        event = feed.receive_json()
    assert (event["inspection_id"], event["camera_id"]) == ("ins-9", "camera-07")
    deadline = time.monotonic() + 10
    while not consumers[0].closed:
        assert time.monotonic() < deadline, "the consumer outlived its client"
        time.sleep(0.05)


def _seconds_until_closed(feed, limit: float) -> float:
    """Read on until the server closes the feed for want of a valid token."""
    start = time.monotonic()
    with pytest.raises(WebSocketDisconnect) as ended:
        while time.monotonic() - start < limit:
            feed.receive_json()
    assert ended.value.code == 1008
    return time.monotonic() - start


def test_the_feed_ends_when_its_token_expires(container, stream):
    container.settings.jwt_access_token_expire_minutes = 8 / 60
    token, _ = container.auth_service.create_access_token("user-1", "viewer")
    with TestClient(create_app()).websocket_connect("/ws/live-feed", ["bearer", token]) as feed:
        assert feed.receive_json()["inspection_id"] == "ins-9"
        assert _seconds_until_closed(feed, limit=15) < 10


def test_the_feed_ends_when_its_user_signs_out(container, stream, monkeypatch):
    monkeypatch.setattr(live_feed_module, "_RECHECK_SECONDS", 0.5, raising=False)
    token, _ = container.auth_service.create_access_token("user-1", "viewer")
    with TestClient(create_app()).websocket_connect("/ws/live-feed", ["bearer", token]) as feed:
        assert feed.receive_json()["inspection_id"] == "ins-9"
        asyncio.run(container.auth_service.logout(token))
        assert _seconds_until_closed(feed, limit=10) < 5
