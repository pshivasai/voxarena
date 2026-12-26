"""A fake LLMClient for tests. Replies come from a handler or a fixed queue."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field

from shared.llm import ChatMessage, JsonSchema


@dataclass
class LLMCall:
    messages: list[ChatMessage]
    model: str
    max_tokens: int
    json_schema: JsonSchema | None
    streamed: bool

    @property
    def system(self) -> str:
        return "\n".join(m.content for m in self.messages if m.role == "system")

    @property
    def prompt(self) -> str:
        return "\n".join(m.content for m in self.messages)


Reply = str | Exception
Handler = Callable[[LLMCall], Reply]


@dataclass
class FakeLLM:
    """Replies with handler(call) if given, else pops from `replies` in order."""

    replies: list[Reply] = field(default_factory=list)
    handler: Handler | None = None
    calls: list[LLMCall] = field(default_factory=list)

    def _reply(self, call: LLMCall) -> str:
        self.calls.append(call)
        reply = self.handler(call) if self.handler else self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float | None = None,
        json_schema: JsonSchema | None = None,
    ) -> str:
        return self._reply(LLMCall(list(messages), model, max_tokens, json_schema, False))

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        model: str,
        max_tokens: int,
        temperature: float | None = None,
    ) -> AsyncIterator[str]:
        text = self._reply(LLMCall(list(messages), model, max_tokens, None, True))
        for word in text.split(" "):
            yield word + " "
