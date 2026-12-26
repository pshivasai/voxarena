"""External services (LLM, STT, TTS) used by the API. Swapped for fakes in tests."""

from dataclasses import dataclass

from dotenv import load_dotenv

from shared.llm import LLMClient
from shared.sarvam import make_client
from shared.sarvam_llm import SarvamLLM
from shared.settings import load_settings
from voice.sarvam_stt import SarvamSTT, SttSettings
from voice.sarvam_tts import SarvamTTS, TtsSettings
from voice.stt import SpeechToText
from voice.tts import TextToSpeech


@dataclass(frozen=True)
class Services:
    llm: LLMClient
    stt: SpeechToText
    tts: TextToSpeech


def sarvam_services() -> Services:
    """Build the real Sarvam-backed services. Raises MissingConfigError without an API key."""
    load_dotenv()
    client = make_client(load_settings())
    return Services(
        llm=SarvamLLM(client),
        stt=SarvamSTT(client, SttSettings()),
        tts=SarvamTTS(client, TtsSettings()),
    )
