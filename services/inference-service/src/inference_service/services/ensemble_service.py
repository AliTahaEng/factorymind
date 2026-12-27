"""Ensemble inference — fan out to multiple model backends, merge results."""
import asyncio
import logging
import time
import uuid

from inference_service.interfaces.i_model_backend import IModelBackend, ModelInput, ModelOutput
from inference_service.metrics import (
    ACTIVE_CONNECTIONS,
    DEFECT_COUNTER,
    INFERENCE_COUNTER,
    INFERENCE_LATENCY,
)
from inference_service.schemas.result import InferenceResult, BoundingBox
from inference_service.services.preprocessor import decode_and_preprocess

logger = logging.getLogger(__name__)

# model_name label of the merged result, beside the names of the single models
ENSEMBLE = "ensemble"


class EnsembleInferenceService:
    """Fans out to yolo + vit + anomaly backends, merges into a single InferenceResult."""

    def __init__(
        self,
        yolo_backend: IModelBackend,
        vit_backend: IModelBackend,
        anomaly_backend: IModelBackend,
        image_width: int = 640,
        image_height: int = 640,
        yolo_conf_threshold: float = 0.25,
        anomaly_threshold: float = 0.5,
        vit_threshold: float = 0.5,
        yolo_model_name: str = "yolov8_defect",
        vit_model_name: str = "vit_classifier",
        anomaly_model_name: str = "efficientad_anomaly",
        model_version: str = "ensemble-v1",
    ):
        self._yolo = yolo_backend
        self._vit = vit_backend
        self._anomaly = anomaly_backend
        self._width = image_width
        self._height = image_height
        self._yolo_conf_threshold = yolo_conf_threshold
        self._anomaly_threshold = anomaly_threshold
        self._vit_threshold = vit_threshold
        self._yolo_model_name = yolo_model_name
        self._vit_model_name = vit_model_name
        self._anomaly_model_name = anomaly_model_name
        self._model_version = model_version

    async def run(self, image_id: str, image_bytes: bytes) -> InferenceResult:
        start = time.perf_counter()
        with ACTIVE_CONNECTIONS.track_inprogress():
            try:
                result = await self._run(image_id, image_bytes)
            except Exception:
                INFERENCE_COUNTER.labels(ENSEMBLE, "error").inc()
                raise
        INFERENCE_LATENCY.labels(ENSEMBLE).observe(time.perf_counter() - start)
        INFERENCE_COUNTER.labels(ENSEMBLE, "defect" if result.defect_detected else "ok").inc()
        if result.defect_detected:
            DEFECT_COUNTER.labels(result.defect_type).inc()
        return result

    async def _infer(
        self, backend: IModelBackend, model_input: ModelInput, threshold: float, score: str = "confidence"
    ) -> ModelOutput:
        start = time.perf_counter()
        try:
            output = await backend.infer(model_input)
        except Exception:
            INFERENCE_COUNTER.labels(model_input.model_name, "error").inc()
            raise
        output.defect_detected = getattr(output, score) >= threshold
        INFERENCE_LATENCY.labels(model_input.model_name).observe(time.perf_counter() - start)
        INFERENCE_COUNTER.labels(
            model_input.model_name, "defect" if output.defect_detected else "ok"
        ).inc()
        return output

    async def _run(self, image_id: str, image_bytes: bytes) -> InferenceResult:
        start = time.perf_counter()
        inspection_id = str(uuid.uuid4())
        image = decode_and_preprocess(image_bytes, self._width, self._height)

        request_id = str(uuid.uuid4())
        model_input_yolo = ModelInput(image=image, model_name=self._yolo_model_name, request_id=request_id)
        model_input_vit = ModelInput(image=image, model_name=self._vit_model_name, request_id=request_id)
        model_input_anomaly = ModelInput(image=image, model_name=self._anomaly_model_name, request_id=request_id)

        yolo_out, vit_out, anomaly_out = await asyncio.gather(
            self._infer(self._yolo, model_input_yolo, self._yolo_conf_threshold),
            self._infer(self._vit, model_input_vit, self._vit_threshold),
            self._infer(self._anomaly, model_input_anomaly, self._anomaly_threshold, score="anomaly_score"),
        )

        # Ensemble decision: defect if any model reaches its threshold
        defect_detected = yolo_out.defect_detected or vit_out.defect_detected or anomaly_out.defect_detected

        # Confidence = max of all
        confidence = max(yolo_out.confidence, vit_out.confidence, anomaly_out.confidence)
        anomaly_score = anomaly_out.anomaly_score

        # Determine defect type from the strongest signal
        defect_type = None
        if defect_detected:
            if yolo_out.bounding_boxes:
                defect_type = yolo_out.bounding_boxes[0].get("label", "defect")
            elif yolo_out.defect_detected:
                defect_type = "defect"
            elif vit_out.defect_detected:
                defect_type = "classification_defect"
            else:
                defect_type = "anomaly"

        bboxes = [BoundingBox(**bb) for bb in yolo_out.bounding_boxes]

        elapsed_ms = int((time.perf_counter() - start) * 1000)
        return InferenceResult(
            image_id=image_id,
            inspection_id=inspection_id,
            defect_detected=defect_detected,
            defect_type=defect_type,
            confidence=confidence,
            anomaly_score=anomaly_score,
            bounding_boxes=bboxes,
            model_version=self._model_version,
            processing_time_ms=elapsed_ms,
            timestamp=int(time.time() * 1000),
        )
