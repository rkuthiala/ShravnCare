"""LLM provider hexagonal port for future Asha / Raksha Setu triage (ADR-007)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class LlmPrompt:
    system_prompt: str
    user_prompt: str
    max_tokens: int = 256


@dataclass(frozen=True, slots=True)
class LlmCompletion:
    provider: str
    model: str
    text: str


@runtime_checkable
class LlmProviderPort(Protocol):
    async def complete(self, prompt: LlmPrompt) -> LlmCompletion: ...
