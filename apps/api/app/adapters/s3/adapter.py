"""AWS S3 production adapter implementing ObjectStoragePort (ADR-007)."""

from __future__ import annotations

import asyncio

import boto3

from app.ports.storage import PresignedUpload


class S3ObjectStorageAdapter:
    """Production ObjectStoragePort adapter backed by AWS S3 presigned URLs."""

    def __init__(self, *, bucket_name: str, region_name: str = "ap-south-1") -> None:
        if not bucket_name:
            raise ValueError("S3 bucket_name is required")
        self._bucket = bucket_name
        self._client = boto3.client("s3", region_name=region_name)

    async def put_object(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> None:
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )

    async def create_presigned_upload(
        self,
        object_key: str,
        content_type: str,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload:
        url = str(
            await asyncio.to_thread(
                self._client.generate_presigned_url,
                ClientMethod="put_object",
                Params={
                    "Bucket": self._bucket,
                    "Key": object_key,
                    "ContentType": content_type,
                },
                ExpiresIn=expires_in_seconds,
            )
        )
        return PresignedUpload(
            object_key=object_key,
            upload_url=url,
            expires_in_seconds=expires_in_seconds,
        )

    async def create_presigned_download(
        self,
        object_key: str,
        expires_in_seconds: int = 300,
    ) -> str:
        return str(
            await asyncio.to_thread(
                self._client.generate_presigned_url,
                ClientMethod="get_object",
                Params={"Bucket": self._bucket, "Key": object_key},
                ExpiresIn=expires_in_seconds,
            )
        )
