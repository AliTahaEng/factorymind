"""WebSocket live feed endpoint."""
import asyncio
import io
import json
import logging

import fastavro
from confluent_kafka import Consumer, KafkaError
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from api_service.container import get_container
from api_service.services.result_ingestion_service import RESULT_SCHEMA

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])


@router.websocket("/ws/live-feed")
async def live_feed(websocket: WebSocket):
    await websocket.accept()
    container = get_container()
    consumer = Consumer({
        "bootstrap.servers": container.settings.kafka_bootstrap_servers,
        "group.id": f"ws-live-{id(websocket)}",
        "auto.offset.reset": "latest",
    })
    consumer.subscribe([container.settings.kafka_results_topic])
    loop = asyncio.get_event_loop()
    try:
        while True:
            msg = await loop.run_in_executor(None, lambda: consumer.poll(timeout=0.5))
            if msg is None:
                await asyncio.sleep(0.05)
                continue
            if msg.error():
                continue
            try:
                record = fastavro.schemaless_reader(io.BytesIO(msg.value()), RESULT_SCHEMA)
                payload = {
                    "image_id": record["image_id"],
                    "inspection_id": record["inspection_id"],
                    "camera_id": record["camera_id"],
                    "defect_detected": record["defect_detected"],
                    "defect_type": record.get("defect_type"),
                    "confidence": record["confidence"],
                    "anomaly_score": record["anomaly_score"],
                    "timestamp": record["timestamp"],
                }
                await websocket.send_text(json.dumps(payload))
            except Exception as exc:
                logger.warning("WS parse error: %s", exc)
    except WebSocketDisconnect:
        pass
    finally:
        consumer.close()
