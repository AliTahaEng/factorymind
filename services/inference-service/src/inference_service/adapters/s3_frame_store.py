"""Keeps each inspected frame in S3, where the api-service reads it for the dashboard."""
import asyncio

import boto3
from botocore.config import Config

from inference_service.interfaces.i_frame_store import IFrameStore


class S3FrameStore(IFrameStore):
    def __init__(self, bucket: str, endpoint_url: str, region: str):
        self._bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region,
            config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1}),
        )

    async def save(self, image_id: str, image_bytes: bytes) -> None:
        # The api-service builds the same key: api_service/adapters/s3_frame_store.py
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=f"frames/{image_id}.jpg",
            Body=image_bytes,
            ContentType="image/jpeg",
        )
