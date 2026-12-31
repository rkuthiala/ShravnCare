"""KYC & onboarding document presigned URL service via ObjectStoragePort (ADR-007)."""

from __future__ import annotations

import posixpath
import re
from uuid import UUID

from app.ports.storage import ObjectStoragePort, PresignedUpload

_ALLOWED_CONTENT_TYPES = frozenset({"application/pdf", "image/jpeg", "image/png"})
_ALLOWED_CATEGORIES = frozenset(
    {"onboarding", "practitioner", "nursing_license", "clinical_artifact", "biowaste"}
)
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,120}$")


class DocumentService:
    """Issues tenant-scoped presigned upload/download URLs via ObjectStoragePort."""

    def __init__(self, storage: ObjectStoragePort) -> None:
        self._storage = storage

    async def request_upload_url(
        self,
        *,
        tenant_id: UUID,
        category: str,
        filename: str,
        content_type: str,
        expires_in_seconds: int = 300,
    ) -> PresignedUpload:
        if content_type not in _ALLOWED_CONTENT_TYPES:
            raise ValueError(f"Unsupported document content_type: {content_type}")
        if not _SAFE_FILENAME_RE.match(filename) or ".." in filename:
            raise ValueError("Invalid filename")
        clean_cat = category.strip().lower()
        if clean_cat not in _ALLOWED_CATEGORIES:
            raise ValueError(f"Unsupported document category: {category}")
        object_key = f"tenants/{tenant_id}/{clean_cat}/{filename}"
        return await self._storage.create_presigned_upload(
            object_key=object_key,
            content_type=content_type,
            expires_in_seconds=expires_in_seconds,
        )

    async def request_download_url(
        self,
        *,
        tenant_id: UUID,
        object_key: str,
        expires_in_seconds: int = 300,
    ) -> str:
        if "\\" in object_key or ".." in object_key or posixpath.normpath(object_key) != object_key:
            raise PermissionError("Cross-tenant or malformed document key forbidden")
        key_pattern = re.compile(
            rf"^tenants/{re.escape(str(tenant_id))}/"
            r"(onboarding|vehicle|driver|medical_staff)/[A-Za-z0-9._-]{1,120}$"
        )
        if not key_pattern.match(object_key):
            raise PermissionError("Cross-tenant document access forbidden")
        return await self._storage.create_presigned_download(
            object_key=object_key,
            expires_in_seconds=expires_in_seconds,
        )
