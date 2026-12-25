"""Sarvam chat completions behind the LLMClient interface."""

from collections.abc import AsyncIterator, Sequence
from typing import Any

from sarvamai import AsyncSarvamAI

from shared.errors import ProviderError
from shared.llm import ChatMessage, JsonSchema
from shared.sarvam import to_provider_error


class SarvamLLM:
    def __init__(self, client: AsyncSarvamAI) -> None:
        self._chat = client.chat

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float | None = None,
        json_schema: JsonSchema | None = None,
    ) -> str:
        request = _request(messages, model, max_tokens, temperature)
        if json_schema:
            name, schema = json_schema
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": name, "schema": schema},
            }
        try:
            response = await self._chat.completions(**request)
        except Exception as exc:
            raise to_provider_error(exc) from exc
        content = response.choices[0].message.content if response.choices else None
        if not content:
            raise ProviderError("Sarvam returned an empty reply (max_tokens may be too low).")
        return str(content)

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float | None = None,
    ) -> AsyncIterator[str]:
        request = _request(messages, model, max_tokens, temperature)
        try:
            chunks = await self._chat.completions(**request, stream=True)
            async for chunk in chunks:
                text = chunk.choices[0].delta.content if chunk.choices else None
                if text:
                    yield str(text)
        except Exception as exc:
            raise to_provider_error(exc) from exc


def _request(
    messages: Sequence[ChatMessage], model: str, max_tokens: int, temperature: float | None
) -> dict[str, Any]:
    request: dict[str, Any] = {
        "messages": [m.model_dump() for m in messages],
        "model": model,
        "max_tokens": max_tokens,
    }
    if temperature is not None:
        request["temperature"] = temperature
    return request
