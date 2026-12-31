"""Secrets management hexagonal port (ADR-007)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class SecretsProviderPort(Protocol):
    def get_secret(self, name: str) -> str: ...
