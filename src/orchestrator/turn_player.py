"""Plays one speaker's turn: phrase -> TTS -> browser, tracking playback so it can stop cleanly."""

import asyncio
import base64
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass, field

from shared.errors import ProviderError
from shared.protocol import NoticeMsg, PhraseMsg, ServerMessage, StopSpeakerMsg
from voice.tts import AudioClip, TextToSpeech

log = logging.getLogger(__name__)
Send = Callable[[ServerMessage], Awaitable[None]]
WORDS_PER_SECOND = 2.5
PLAYBACK_SLACK_S = 3.0


@dataclass(frozen=True)
class PlayedTurn:
    text: str
    """What the browser actually started playing."""
    interrupted: bool
    start_s: float
    end_s: float


@dataclass
class _Phrase:
    id: str
    text: str
    started: bool = False
    ended: bool = False


@dataclass
class TurnPlayer:
    speaker_id: str
    voice: str
    tts: TextToSpeech
    send: Send
    clock: Callable[[], float]
    ready: Mapping[str, AudioClip] = field(default_factory=dict)
    """Pre-synthesized audio by phrase text."""
    playback_timeout_s: float | None = None
    """Give up waiting for playback reports after this long (default: estimated from text)."""

    def __post_init__(self) -> None:
        self._phrases: list[_Phrase] = []
        self._by_id: dict[str, _Phrase] = {}
        self._stopped = False
        self._changed = asyncio.Event()
        self._start_s: float | None = None

    @property
    def phrase_ids(self) -> set[str]:
        return set(self._by_id)

    async def play(self, phrases: AsyncIterator[str]) -> PlayedTurn:
        async for text in phrases:
            if self._stopped:
                break
            audio = await self._synthesize(text)
            if self._stopped:
                break
            await self._send_phrase(text, audio)
        await self._wait_for_playback()
        return self._result()

    async def stop(self) -> None:
        """Stop after the phrase that is playing now; drop everything after it."""
        if self._stopped:
            return
        self._stopped = True
        playing = next((p for p in self._phrases if p.started and not p.ended), None)
        await self.send(
            StopSpeakerMsg(
                speaker_id=self.speaker_id, after_phrase_id=playing.id if playing else None
            )
        )
        self._changed.set()

    def on_playback(self, phrase_id: str, state: str) -> None:
        phrase = self._by_id.get(phrase_id)
        if phrase is None:
            return
        phrase.started = True
        if self._start_s is None:
            self._start_s = self.clock()
        if state == "ended":
            phrase.ended = True
        self._changed.set()

    async def _synthesize(self, text: str) -> AudioClip | None:
        if text in self.ready:
            return self.ready[text]
        try:
            return await self.tts.synthesize(text, self.voice)
        except (ProviderError, ValueError) as exc:
            log.warning("TTS failed for %s: %s", self.speaker_id, exc)
            await self.send(NoticeMsg(message="A voice failed to load; showing text instead."))
            return None

    async def _send_phrase(self, text: str, audio: AudioClip | None) -> None:
        phrase = _Phrase(id=uuid.uuid4().hex[:10], text=text)
        self._phrases.append(phrase)
        self._by_id[phrase.id] = phrase
        await self.send(
            PhraseMsg(
                phrase_id=phrase.id,
                speaker_id=self.speaker_id,
                text=text,
                audio_b64=base64.b64encode(audio.audio).decode() if audio else None,
                mime=audio.mime_type if audio else None,
            )
        )

    def _done(self) -> bool:
        if self._stopped:
            return all(p.ended or not p.started for p in self._phrases)
        return all(p.ended for p in self._phrases)

    async def _wait_for_playback(self) -> None:
        timeout = self.playback_timeout_s
        if timeout is None:
            words = sum(len(p.text.split()) for p in self._phrases)
            timeout = words / WORDS_PER_SECOND + PLAYBACK_SLACK_S
        try:
            async with asyncio.timeout(timeout):
                while not self._done():
                    self._changed.clear()
                    await self._changed.wait()
        except TimeoutError:
            log.warning("No playback report for %s; assuming the turn finished", self.speaker_id)
            for phrase in self._phrases:
                phrase.started = phrase.started or not self._stopped

    def _result(self) -> PlayedTurn:
        spoken = [p.text for p in self._phrases if p.started]
        end = self.clock()
        return PlayedTurn(
            text=" ".join(spoken),
            interrupted=self._stopped,
            start_s=self._start_s if self._start_s is not None else end,
            end_s=end,
        )
