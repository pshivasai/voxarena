"""Sarvam realtime speech-to-text (saaras) behind the SpeechToText interface."""

import base64
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import Any

from sarvamai import AsyncSarvamAI
from sarvamai.types.realtime_audio_input import RealtimeAudioInput
from sarvamai.types.realtime_end import RealtimeEnd
from sarvamai.types.realtime_error import RealtimeError
from sarvamai.types.realtime_session_end import RealtimeSessionEnd
from sarvamai.types.realtime_transcript_final import RealtimeTranscriptFinal
from sarvamai.types.realtime_transcript_partial import RealtimeTranscriptPartial
from sarvamai.types.realtime_vad_speech_end import RealtimeVadSpeechEnd
from sarvamai.types.realtime_vad_speech_start import RealtimeVadSpeechStart

from shared.sarvam import to_provider_error
from voice.stt import SttEvent

MAX_FRAME_BYTES = 16_000
"""Sarvam rejects single frames larger than this on stream_type=fast (500 ms at 16 kHz)."""


@dataclass(frozen=True)
class SttSettings:
    model: str = "saaras:v4"
    language_code: str = "en-IN"
    stream_type: str = "fast"
    sample_rate: int = 16_000
    silence_duration_ms: int = 500


class SarvamSttStream:
    def __init__(self, socket: Any) -> None:
        self._socket = socket

    async def send_audio(self, pcm: bytes) -> None:
        for start in range(0, len(pcm), MAX_FRAME_BYTES):
            frame = pcm[start : start + MAX_FRAME_BYTES]
            audio = base64.b64encode(frame).decode("ascii")
            await self._socket.send_realtime_audio_input(RealtimeAudioInput(audio=audio))

    async def events(self) -> AsyncIterator[SttEvent]:
        try:
            async for message in self._socket:
                if isinstance(message, RealtimeSessionEnd):
                    return
                event = to_stt_event(message)
                if event:
                    yield event
        except Exception as exc:
            raise to_provider_error(exc) from exc

    async def close(self) -> None:
        await self._socket.send_realtime_end(RealtimeEnd())


class SarvamSTT:
    def __init__(self, client: AsyncSarvamAI, settings: SttSettings) -> None:
        self._streaming = client.speech_to_text_realtime_streaming
        self._settings = settings

    @asynccontextmanager
    async def open(self) -> AsyncIterator[SarvamSttStream]:
        s = self._settings
        async with AsyncExitStack() as stack:
            try:
                socket = await stack.enter_async_context(
                    self._streaming.connect(
                        language_code=s.language_code,
                        model=s.model,
                        stream_type=s.stream_type,
                        encoding="linear16",
                        sample_rate=str(s.sample_rate),
                        silence_duration_ms=str(s.silence_duration_ms),
                    )
                )
            except Exception as exc:
                raise to_provider_error(exc) from exc
            yield SarvamSttStream(socket)


def to_stt_event(message: Any) -> SttEvent | None:
    """Map a Sarvam realtime message to an SttEvent; None for messages we ignore."""
    if isinstance(message, RealtimeVadSpeechStart):
        return SttEvent(kind="speech_start", utterance_idx=message.utterance_idx)
    if isinstance(message, RealtimeTranscriptPartial):
        return SttEvent(kind="partial", utterance_idx=message.utterance_idx, text=message.text)
    if isinstance(message, RealtimeTranscriptFinal):
        return SttEvent(kind="final", utterance_idx=message.utterance_idx, text=message.text)
    if isinstance(message, RealtimeVadSpeechEnd):
        return SttEvent(kind="speech_end", utterance_idx=message.utterance_idx)
    if isinstance(message, RealtimeError):
        return SttEvent(
            kind="error", text=f"{message.code}: {message.message}", fatal=message.is_fatal
        )
    return None
