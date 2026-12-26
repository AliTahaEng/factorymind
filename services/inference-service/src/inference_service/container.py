"""Dependency injection container — wires adapters to services."""
import logging

from inference_service.config import Settings
from inference_service.adapters.fake_triton_adapter import FakeTritonAdapter
from inference_service.adapters.kafka_consumer_adapter import KafkaConsumerAdapter
from inference_service.adapters.kafka_publisher_adapter import KafkaPublisherAdapter
from inference_service.adapters.s3_frame_store import S3FrameStore
from inference_service.services.ensemble_service import EnsembleInferenceService
from inference_service.worker.consumer_worker import ConsumerWorker

logger = logging.getLogger(__name__)

_container: "ServiceContainer | None" = None


class ServiceContainer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._setup_backends(settings)
        self.ensemble = EnsembleInferenceService(
            yolo_backend=self._yolo,
            vit_backend=self._vit,
            anomaly_backend=self._anomaly,
            image_width=settings.image_width,
            image_height=settings.image_height,
            yolo_conf_threshold=settings.yolo_confidence_threshold,
            anomaly_threshold=settings.anomaly_threshold,
            vit_threshold=settings.vit_defect_threshold,
            yolo_model_name=settings.yolo_model_name,
            vit_model_name=settings.vit_model_name,
            anomaly_model_name=settings.anomaly_model_name,
            model_version=self._model_version,
        )
        if settings.enable_kafka_consumer:
            self.consumer = KafkaConsumerAdapter(
                bootstrap_servers=settings.kafka_bootstrap_servers,
                topic=settings.kafka_input_topic,
                group_id=settings.kafka_consumer_group,
            )
            self.publisher = KafkaPublisherAdapter(
                bootstrap_servers=settings.kafka_bootstrap_servers,
            )
            self.worker = ConsumerWorker(
                consumer=self.consumer,
                publisher=self.publisher,
                ensemble=self.ensemble,
                output_topic=settings.kafka_output_topic,
                frames=S3FrameStore(
                    bucket=settings.s3_raw_bucket,
                    endpoint_url=settings.s3_endpoint_url,
                    region=settings.aws_region,
                ),
            )
        else:
            self.worker = None

    def _setup_backends(self, settings: Settings):
        if settings.enable_triton:
            from inference_service.adapters.triton_adapter import TritonAdapter
            self._yolo = TritonAdapter(settings.triton_host, settings.triton_port)
            self._vit = TritonAdapter(settings.triton_host, settings.triton_port)
            self._anomaly = TritonAdapter(settings.triton_host, settings.triton_port)
            self._model_version = "ensemble-v1"
            logger.info("Using TritonAdapter backends")
            return
        self._yolo = FakeTritonAdapter(defect_probability=0.1)
        self._vit = FakeTritonAdapter(defect_probability=0.1)
        self._anomaly = FakeTritonAdapter(defect_probability=0.1)
        self._model_version = "stub-adapter"
        logger.warning("Using FakeTritonAdapter backends: the scores are random")


def init_container(settings: Settings) -> ServiceContainer:
    global _container
    _container = ServiceContainer(settings)
    return _container


def get_container() -> ServiceContainer:
    if _container is None:
        raise RuntimeError("Container not initialized")
    return _container
