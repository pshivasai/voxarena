"""Fake Sarvam SDK clients for tests. No network, no API key.

Each fake checks its call against the real SDK method's signature, so a wrong
argument name fails in tests instead of against the live API.
"""

from __future__ import annotations

import inspect
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any

from sarvamai.chat.client import AsyncChatClient
from sarvamai.speech_to_text_realtime_streaming.client import (
    AsyncSpeechToTextRealtimeStreamingClient,
)
from sarvamai.text_to_speech.client import AsyncTextToSpeechClient


def check_signature(real_method: Callable[..., Any], kwargs: dict[str, Any]) -> None:
    """Raise TypeError if kwargs don't fit the real SDK method's signature."""
    inspect.signature(real_method).bind(None, **kwargs)


def chat_response(content: str | None) -> SimpleNamespace:
    message = SimpleNamespace(content=content)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def chat_chunk(content: str | None) -> SimpleNamespace:
    if content is None:
        return SimpleNamespace(choices=[])
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content))])


class FakeChat:
    def __init__(self, result: Any = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def completions(self, **kwargs: Any) -> Any:
        check_signature(AsyncChatClient.completions, kwargs)
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        if kwargs.get("stream"):
            return _aiter(self.result)
        return self.result


async def _aiter(items: Iterable[Any]) -> AsyncIterator[Any]:
    for item in items:
        yield item


class FakeSttSocket:
    def __init__(self, messages: list[Any]) -> None:
        self.messages = messages
        self.sent_audio: list[Any] = []
        self.ended = False

    async def send_realtime_audio_input(self, message: Any) -> None:
        self.sent_audio.append(message)

    async def send_realtime_end(self, message: Any) -> None:
        self.ended = True

    async def __aiter__(self) -> AsyncIterator[Any]:
        for message in self.messages:
            if isinstance(message, Exception):
                raise message
            yield message


class FakeSttStreaming:
    def __init__(self, socket: FakeSttSocket | None = None, error: Exception | None = None):
        self.socket = socket
        self.error = error
        self.connect_kwargs: dict[str, Any] = {}

    @asynccontextmanager
    async def connect(self, **kwargs: Any) -> AsyncIterator[FakeSttSocket]:
        check_signature(AsyncSpeechToTextRealtimeStreamingClient.connect, kwargs)
        self.connect_kwargs = kwargs
        if self.error:
            raise self.error
        assert self.socket is not None
        yield self.socket


class FakeTts:
    def __init__(self, audios: list[str] | None = None, error: Exception | None = None):
        self.audios = audios or []
        self.error = error
        self.calls: list[dict[str, Any]] = []

    async def convert(self, **kwargs: Any) -> SimpleNamespace:
        check_signature(AsyncTextToSpeechClient.convert, kwargs)
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(audios=self.audios)


class FakeSarvamClient:
    def __init__(
        self,
        chat: FakeChat | None = None,
        stt: FakeSttStreaming | None = None,
        tts: FakeTts | None = None,
    ) -> None:
        self.chat = chat or FakeChat()
        self.speech_to_text_realtime_streaming = stt or FakeSttStreaming()
        self.text_to_speech = tts or FakeTts()
