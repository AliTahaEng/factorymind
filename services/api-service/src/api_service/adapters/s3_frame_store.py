"""Reads the frames that the inference-service keeps in S3."""
import asyncio

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from api_service.interfaces.i_frame_store import IFrameStore


class S3FrameStore(IFrameStore):
    def __init__(self, bucket: str, endpoint_url: str, region: str):
        self._bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region,
            config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1}),
        )

    async def get(self, image_id: str) -> bytes | None:
        # Written by inference_service/adapters/s3_frame_store.py
        return await asyncio.to_thread(self._read, f"frames/{image_id}.jpg")

    def _read(self, key: str) -> bytes | None:
        try:
            return self._client.get_object(Bucket=self._bucket, Key=key)["Body"].read()
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "NoSuchBucket"):
                return None
            raise
