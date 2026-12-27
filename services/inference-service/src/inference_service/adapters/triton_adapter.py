"""Triton gRPC adapter — production ML backend."""
import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from inference_service.interfaces.i_model_backend import IModelBackend, ModelInput, ModelOutput


class TritonAdapter(IModelBackend):
    """Calls NVIDIA Triton Inference Server via gRPC."""

    def __init__(self, host: str, port: int):
        self._host = host
        self._port = port
        self._client = None
        # The client blocks and is not thread-safe: one thread each, so three models still answer side by side
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="triton")

    def _get_client(self):
        if self._client is None:
            try:
                import tritonclient.grpc as grpcclient
                self._client = grpcclient.InferenceServerClient(
                    url=f"{self._host}:{self._port}", verbose=False
                )
            except ImportError:
                raise RuntimeError("tritonclient is not installed: pip install '.[ml]'") from None
        return self._client

    async def infer(self, model_input: ModelInput) -> ModelOutput:
        return await asyncio.get_running_loop().run_in_executor(self._thread, self._infer, model_input)

    def _infer(self, model_input: ModelInput) -> ModelOutput:
        # Errors are not caught here: an unreachable model must not pass a part as good.
        start = time.perf_counter()
        client = self._get_client()
        import tritonclient.grpc as grpcclient
        # Prepare input tensor: (1, 3, H, W) float32
        img = model_input.image  # (H, W, 3)
        inp = np.transpose(img, (2, 0, 1))[np.newaxis].astype(np.float32)
        triton_input = grpcclient.InferInput("input__0", inp.shape, "FP32")
        triton_input.set_data_from_numpy(inp)
        outputs = [grpcclient.InferRequestedOutput("output__0")]
        result = client.infer(model_name=model_input.model_name, inputs=[triton_input], outputs=outputs)
        raw = result.as_numpy("output__0")
        latency = (time.perf_counter() - start) * 1000
        # Minimal parsing: treat first output value as confidence. A detector needs its
        # own parser here to return bounding boxes.
        confidence = float(raw.flatten()[0]) if raw.size > 0 else 0.0
        return ModelOutput(
            model_name=model_input.model_name,
            request_id=model_input.request_id,
            raw_outputs={"output__0": raw.tolist()},
            confidence=confidence,
            anomaly_score=confidence,
            latency_ms=latency,
        )

    async def health_check(self) -> bool:
        try:
            return await asyncio.get_running_loop().run_in_executor(
                self._thread, lambda: self._get_client().is_server_live()
            )
        except Exception:
            return False
