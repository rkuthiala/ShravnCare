"""AWS Secrets Manager production adapter implementing SecretsProviderPort (ADR-007)."""

from __future__ import annotations

import asyncio

import boto3


class AwsSecretsManagerAdapter:
    """Fail-closed production SecretsProviderPort backed by AWS Secrets Manager."""

    def __init__(self, *, region_name: str = "ap-south-1") -> None:
        if not region_name:
            raise ValueError("AWS region_name is required for Secrets Manager")
        self._client = boto3.client("secretsmanager", region_name=region_name)

    async def get_secret(self, name: str) -> str:
        if not name:
            raise KeyError("Secret name must be non-empty")
        resp = await asyncio.to_thread(self._client.get_secret_value, SecretId=name)
        val = resp.get("SecretString")
        if not isinstance(val, str) or not val:
            raise KeyError(f"Secret value missing for {name}")
        return val
