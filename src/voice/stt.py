"""Speech-to-text interface: a live stream of the user's speech."""

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Literal, Protocol

from pydantic import BaseModel

SttEventKind = Literal["speech_start", "partial", "final", "speech_end", "error"]


class SttEvent(BaseModel):
    kind: SttEventKind
    utterance_idx: int | None = None
    text: str = ""
    fatal: bool = False


class SttStream(Protocol):
    async def send_audio(self, pcm: bytes) -> None:
        """Send 16-bit little-endian mono PCM at the configured sample rate."""
        ...

    def events(self) -> AsyncIterator[SttEvent]:
        """Yield speech events until the session ends."""
        ...

    async def close(self) -> None:
        """Ask the provider to finalize pending speech and end the session."""
        ...


class SpeechToText(Protocol):
    def open(self) -> AbstractAsyncContextManager[SttStream]:
        """Open a live transcription session. Raises ProviderError on failure."""
        ...
