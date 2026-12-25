"""Sarvam text-to-speech (bulbul) behind the TextToSpeech interface."""

import base64
from dataclasses import dataclass

from sarvamai import AsyncSarvamAI

from shared.errors import ProviderError
from shared.sarvam import to_provider_error
from voice.tts import AudioClip


@dataclass(frozen=True)
class TtsSettings:
    model: str = "bulbul:v4-flash"
    language_code: str = "en-IN"
    sample_rate: int = 24_000


class SarvamTTS:
    def __init__(self, client: AsyncSarvamAI, settings: TtsSettings) -> None:
        self._tts = client.text_to_speech
        self._settings = settings

    async def synthesize(self, text: str, voice: str) -> AudioClip:
        if not text.strip():
            raise ValueError("Cannot synthesize blank text.")
        s = self._settings
        try:
            response = await self._tts.convert(
                text=text,
                target_language_code=s.language_code,
                speaker=voice,
                model=s.model,
                speech_sample_rate=s.sample_rate,
                output_audio_codec="wav",
            )
        except Exception as exc:
            raise to_provider_error(exc) from exc
        if not response.audios:
            raise ProviderError("Sarvam TTS returned no audio.")
        return AudioClip(audio=base64.b64decode(response.audios[0]), mime_type="audio/wav")
