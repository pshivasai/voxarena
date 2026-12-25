"""Text-to-speech interface: one phrase in, one audio clip out."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AudioClip:
    audio: bytes
    mime_type: str


class TextToSpeech(Protocol):
    async def synthesize(self, text: str, voice: str) -> AudioClip:
        """Speak one phrase in the given voice. Raises ProviderError on failure."""
        ...
