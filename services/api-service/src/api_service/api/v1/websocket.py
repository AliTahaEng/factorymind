"""WebSocket live feed endpoint."""
import asyncio
import io
import json
import logging
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import fastavro
from confluent_kafka import Consumer
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from jose import JWTError
from api_service.container import get_container
from api_service.metrics import ACTIVE_WEBSOCKET_CONNECTIONS
from api_service.services.result_ingestion_service import RESULT_SCHEMA

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])

# A browser cannot set headers on a WebSocket. It offers the subprotocols
# ["bearer", <token>]: in the URL the token would end up in every access log.
_SUBPROTOCOL = "bearer"

# How often an open feed asks whether its token has been revoked
_RECHECK_SECONDS = 30.0


async def _next_check(websocket: WebSocket) -> float | None:
    """When to look at the client's token again: at its expiry at the latest. None: refuse the client now."""
    offered = websocket.scope.get("subprotocols", [])
    if len(offered) != 2 or offered[0] != _SUBPROTOCOL:
        return None
    try:
        payload = await get_container().auth_service.verify_token(offered[1])
    except JWTError:
        return None
    return min(time.time() + _RECHECK_SECONDS, payload["exp"])


async def _until_closed(websocket: WebSocket) -> None:
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass


def _event(value: bytes) -> str:
    record = fastavro.schemaless_reader(io.BytesIO(value), RESULT_SCHEMA)
    return json.dumps({
        "image_id": record["image_id"],
        "inspection_id": record["inspection_id"],
        "camera_id": record["camera_id"],
        "defect_detected": record["defect_detected"],
        "defect_type": record.get("defect_type"),
        "confidence": record["confidence"],
        "anomaly_score": record["anomaly_score"],
        "timestamp": record["timestamp"],
    })


@router.websocket("/ws/live-feed")
async def live_feed(websocket: WebSocket):
    check_at = await _next_check(websocket)
    if check_at is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await websocket.accept(subprotocol=_SUBPROTOCOL)
    settings = get_container().settings
    consumer = Consumer({
        "bootstrap.servers": settings.kafka_bootstrap_servers,
        "group.id": f"ws-live-{uuid.uuid4()}",
        "auto.offset.reset": "latest",
    })
    consumer.subscribe([settings.kafka_results_topic])
    loop = asyncio.get_running_loop()
    # One thread per consumer: it may only be closed after the poll in flight has returned
    kafka = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-feed")
    closed = asyncio.create_task(_until_closed(websocket))
    ACTIVE_WEBSOCKET_CONNECTIONS.inc()
    try:
        while not closed.done():
            if time.time() >= check_at:
                check_at = await _next_check(websocket)
                if check_at is None:
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    break
            msg = await loop.run_in_executor(kafka, consumer.poll, 0.5)
            if msg is None or msg.error():
                continue
            try:
                event = _event(msg.value())
            except Exception as exc:
                logger.warning("WS parse error: %s", exc)
                continue
            await websocket.send_text(event)
    except (WebSocketDisconnect, RuntimeError):
        pass  # closed between the check and the send
    finally:
        ACTIVE_WEBSOCKET_CONNECTIONS.dec()
        closed.cancel()
        kafka.submit(consumer.close)
        kafka.shutdown(wait=False)
