import base64

import pytest
from sarvamai.errors import TooManyRequestsError

from shared.errors import RateLimitedError
from tests.fakes.sarvam import FakeSarvamClient, FakeTts
from voice.sarvam_tts import SarvamTTS, TtsSettings


def make_tts(fake: FakeTts) -> SarvamTTS:
    return SarvamTTS(FakeSarvamClient(tts=fake), TtsSettings())  # type: ignore[arg-type]


async def test_synthesize_decodes_audio_and_passes_voice() -> None:
    fake = FakeTts(audios=[base64.b64encode(b"RIFFwav").decode()])

    clip = await make_tts(fake).synthesize("Hello everyone.", voice="simran_en_customer")

    assert clip.audio == b"RIFFwav"
    assert clip.mime_type == "audio/wav"
    call = fake.calls[0]
    assert call["text"] == "Hello everyone."
    assert call["speaker"] == "simran_en_customer"
    assert call["model"] == "bulbul:v4-flash"
    assert call["target_language_code"] == "en-IN"


async def test_blank_text_is_rejected_without_calling_api() -> None:
    fake = FakeTts()
    with pytest.raises(ValueError):
        await make_tts(fake).synthesize("   ", voice="v")
    assert fake.calls == []


async def test_rate_limit_becomes_rate_limited_error() -> None:
    fake = FakeTts(error=TooManyRequestsError(body={}))
    with pytest.raises(RateLimitedError):
        await make_tts(fake).synthesize("hi", voice="v")
