"""LLM interface used by agents, topics, orchestrator and evaluation."""

from collections.abc import AsyncIterator, Sequence
from typing import Any, Literal, Protocol

from pydantic import BaseModel

JsonSchema = tuple[str, dict[str, Any]]
"""A (name, JSON schema) pair for structured output."""


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMClient(Protocol):
    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float | None = None,
        json_schema: JsonSchema | None = None,
    ) -> str:
        """Return the full reply text. Raises ProviderError on failure."""
        ...

    def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float | None = None,
    ) -> AsyncIterator[str]:
        """Yield reply text as it is generated. Raises ProviderError on failure."""
        ...
