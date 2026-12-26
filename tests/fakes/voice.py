"""Fake STT and TTS for runtime tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from shared.errors import ProviderError
from voice.stt import SttEvent
from voice.tts import AudioClip


class FakeSttStream:
    def __init__(self) -> None:
        self.queue: asyncio.Queue[SttEvent | None] = asyncio.Queue()
        self.audio: list[bytes] = []
        self.closed = False

    async def send_audio(self, pcm: bytes) -> None:
        self.audio.append(pcm)

    async def events(self) -> AsyncIterator[SttEvent]:
        while (event := await self.queue.get()) is not None:
            yield event

    async def close(self) -> None:
        self.closed = True


class FakeSTT:
    def __init__(self) -> None:
        self.stream = FakeSttStream()
        self.opened = asyncio.Event()

    @asynccontextmanager
    async def open(self) -> AsyncIterator[FakeSttStream]:
        self.opened.set()
        yield self.stream

    async def say(self, *events: SttEvent) -> None:
        for event in events:
            await self.stream.queue.put(event)


class FakeTTS:
    def __init__(self, fail_on: str | None = None) -> None:
        self.fail_on = fail_on
        self.calls: list[tuple[str, str]] = []

    async def synthesize(self, text: str, voice: str) -> AudioClip:
        self.calls.append((text, voice))
        if self.fail_on and self.fail_on in text:
            raise ProviderError("tts down")
        return AudioClip(audio=f"wav:{text}".encode(), mime_type="audio/wav")
