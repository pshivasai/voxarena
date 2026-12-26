"""WebSocket messages between the browser and the session runtime (see API_SPEC.md)."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter

from shared.transcript import Utterance

# Browser -> server (audio itself travels as binary frames: 16 kHz mono PCM16).


class ClientStart(BaseModel):
    type: Literal["start"] = "start"


class ClientMic(BaseModel):
    type: Literal["mic"] = "mic"
    on: bool


class ClientPlayback(BaseModel):
    type: Literal["playback"] = "playback"
    phrase_id: str
    state: Literal["started", "ended"]


class ClientEnd(BaseModel):
    type: Literal["end"] = "end"


ClientMessage = Annotated[
    ClientStart | ClientMic | ClientPlayback | ClientEnd, Field(discriminator="type")
]
_client_adapter: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


def parse_client_message(raw: str) -> ClientMessage:
    """Raises pydantic.ValidationError for malformed or unknown messages."""
    return _client_adapter.validate_json(raw)


# Server -> browser.


class PhraseMsg(BaseModel):
    type: Literal["phrase"] = "phrase"
    phrase_id: str
    speaker_id: str
    text: str
    audio_b64: str | None = None
    """Base64 audio; None if TTS failed (the browser shows the text instead)."""
    mime: str | None = None


class StopSpeakerMsg(BaseModel):
    type: Literal["stop_speaker"] = "stop_speaker"
    speaker_id: str
    after_phrase_id: str | None
    """Finish this phrase, drop the rest. None: stop now."""


class FloorMsg(BaseModel):
    type: Literal["floor"] = "floor"
    speaker_id: str | None


class UserPartialMsg(BaseModel):
    type: Literal["user_partial"] = "user_partial"
    text: str


class UtteranceMsg(BaseModel):
    type: Literal["utterance"] = "utterance"
    index: int
    """Position in the transcript; a later message with the same index replaces it."""
    utterance: Utterance


class TimerMsg(BaseModel):
    type: Literal["timer"] = "timer"
    remaining_s: int


class NoticeMsg(BaseModel):
    type: Literal["notice"] = "notice"
    message: str


class SessionEndedMsg(BaseModel):
    type: Literal["session_ended"] = "session_ended"
    reason: Literal["time_up", "user_ended", "error"]


ServerMessage = (
    PhraseMsg
    | StopSpeakerMsg
    | FloorMsg
    | UserPartialMsg
    | UtteranceMsg
    | TimerMsg
    | NoticeMsg
    | SessionEndedMsg
)
