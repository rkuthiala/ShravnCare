"""Object storage hexagonal port (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class PresignedUpload:
    object_key: str
    upload_url: str
    expires_in_seconds: int


@runtime_checkable
class ObjectStoragePort(Protocol):
    async def put_object(
        self,
        object_key: str,
        data: bytes,
        content_type: str,
    ) -> None: ...

    async def create_presigned_upload(
        self,
        object_key: str,
        content_type: str,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload: ...

    async def create_presigned_download(
        self,
        object_key: str,
        expires_in_seconds: int = 300,
    ) -> str: ...
