import base64

import pytest
from sarvamai.types.realtime_error import RealtimeError
from sarvamai.types.realtime_pong import RealtimePong
from sarvamai.types.realtime_session_end import RealtimeSessionEnd
from sarvamai.types.realtime_transcript_final import RealtimeTranscriptFinal
from sarvamai.types.realtime_transcript_partial import RealtimeTranscriptPartial
from sarvamai.types.realtime_vad_speech_end import RealtimeVadSpeechEnd
from sarvamai.types.realtime_vad_speech_start import RealtimeVadSpeechStart

from shared.errors import ProviderError
from tests.fakes.sarvam import FakeSarvamClient, FakeSttSocket, FakeSttStreaming
from voice.sarvam_stt import MAX_FRAME_BYTES, SarvamSTT, SttSettings
from voice.stt import SttEvent


def make_stt(streaming: FakeSttStreaming) -> SarvamSTT:
    return SarvamSTT(FakeSarvamClient(stt=streaming), SttSettings())  # type: ignore[arg-type]


async def test_events_are_mapped_and_stream_stops_at_session_end() -> None:
    socket = FakeSttSocket(
        [
            RealtimeVadSpeechStart(utterance_idx=0),
            RealtimeTranscriptPartial(utterance_idx=0, text="I think"),
            RealtimePong(),
            RealtimeTranscriptFinal(utterance_idx=0, text="I think AI helps."),
            RealtimeVadSpeechEnd(utterance_idx=0),
            RealtimeSessionEnd(request_id="r1"),
            RealtimeTranscriptPartial(utterance_idx=1, text="never reached"),
        ]
    )
    async with make_stt(FakeSttStreaming(socket)).open() as stream:
        events = [e async for e in stream.events()]

    assert events == [
        SttEvent(kind="speech_start", utterance_idx=0),
        SttEvent(kind="partial", utterance_idx=0, text="I think"),
        SttEvent(kind="final", utterance_idx=0, text="I think AI helps."),
        SttEvent(kind="speech_end", utterance_idx=0),
    ]


async def test_errors_are_reported_with_fatal_flag() -> None:
    error = RealtimeError(code="inactivity_timeout", is_fatal=True, message="idle")
    socket = FakeSttSocket([error])
    async with make_stt(FakeSttStreaming(socket)).open() as stream:
        events = [e async for e in stream.events()]

    assert events == [SttEvent(kind="error", text="inactivity_timeout: idle", fatal=True)]


async def test_audio_is_base64_encoded_and_split_into_allowed_frames() -> None:
    socket = FakeSttSocket([])
    pcm = bytes(range(256)) * ((MAX_FRAME_BYTES * 2 + 100) // 256 + 1)
    async with make_stt(FakeSttStreaming(socket)).open() as stream:
        await stream.send_audio(pcm)

    frames = [base64.b64decode(m.audio) for m in socket.sent_audio]
    assert all(len(f) <= MAX_FRAME_BYTES for f in frames)
    assert b"".join(frames) == pcm


async def test_empty_audio_sends_nothing() -> None:
    socket = FakeSttSocket([])
    async with make_stt(FakeSttStreaming(socket)).open() as stream:
        await stream.send_audio(b"")
    assert socket.sent_audio == []


async def test_close_sends_end_message() -> None:
    socket = FakeSttSocket([])
    async with make_stt(FakeSttStreaming(socket)).open() as stream:
        await stream.close()
    assert socket.ended


async def test_connect_passes_settings() -> None:
    streaming = FakeSttStreaming(FakeSttSocket([]))
    async with make_stt(streaming).open():
        pass
    kwargs = streaming.connect_kwargs
    assert kwargs["model"] == "saaras:v4"
    assert kwargs["language_code"] == "en-IN"
    assert kwargs["stream_type"] == "fast"
    assert kwargs["sample_rate"] == "16000"


async def test_connect_failure_raises_provider_error() -> None:
    streaming = FakeSttStreaming(error=OSError("refused"))
    with pytest.raises(ProviderError):
        async with make_stt(streaming).open():
            pass


async def test_socket_drop_mid_stream_raises_provider_error() -> None:
    socket = FakeSttSocket([RealtimeVadSpeechStart(utterance_idx=0), ConnectionError("dropped")])
    async with make_stt(FakeSttStreaming(socket)).open() as stream:
        with pytest.raises(ProviderError):
            _ = [e async for e in stream.events()]
