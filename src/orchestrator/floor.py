"""Floor manager: the session's turn-taking state machine.

Pure logic: it takes events (speech, playback, clock ticks) and returns commands. It does
no I/O, so every rule is testable with exact times. `now` is seconds since session start.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from config.catalog import Catalog
from config.session import SessionConfig
from orchestrator.moderator import ActionKind, Moderator, ModeratorAction
from orchestrator.traffic import Candidate, TrafficController
from shared.participants import HUMAN_ID, MODERATOR_ID
from shared.transcript import Transcript

_SCRIPTED: set[ActionKind] = {"open", "time_warning", "close"}


@dataclass(frozen=True)
class Started:
    now: float


@dataclass(frozen=True)
class HumanSpeechStart:
    now: float


@dataclass(frozen=True)
class HumanPartial:
    now: float
    text: str


@dataclass(frozen=True)
class HumanSpeechEnd:
    now: float


@dataclass(frozen=True)
class TurnFinished:
    now: float
    speaker_id: str


@dataclass(frozen=True)
class Tick:
    now: float
    candidates: Sequence[Candidate] = field(default_factory=tuple)


@dataclass(frozen=True)
class UserEnded:
    now: float


Event = Started | HumanSpeechStart | HumanPartial | HumanSpeechEnd | TurnFinished | Tick | UserEnded


@dataclass(frozen=True)
class GiveFloor:
    speaker_id: str


@dataclass(frozen=True)
class ModeratorSpeak:
    action: ModeratorAction


@dataclass(frozen=True)
class StopSpeaker:
    speaker_id: str


@dataclass(frozen=True)
class EndSession:
    reason: Literal["time_up", "user_ended"]


Command = GiveFloor | ModeratorSpeak | StopSpeaker | EndSession


class FloorManager:
    def __init__(
        self,
        session: SessionConfig,
        catalog: Catalog,
        transcript: Transcript,
        controller: TrafficController,
        moderator: Moderator,
    ) -> None:
        self._style = catalog.styles[session.style]
        self._mod = catalog.moderation
        self._duration_s = session.duration_minutes * 60
        self._transcript = transcript
        self._controller = controller
        self._moderator = moderator

        self._started = False
        self._opened = False
        self._warned = False
        self._closing_since: float | None = None
        self._opened_close = False
        self._ended = False
        self._floor: str | None = None
        self._last_turn_end = 0.0
        self._last_interjection = float("-inf")
        self._moderator_target: str | None = None
        self._invite: tuple[str, float] | None = None
        self._human_speaking = False
        self._human_since = 0.0
        self._human_words = 0
        self._stop_requested = False

    @property
    def floor(self) -> str | None:
        return self._floor

    @property
    def ended(self) -> bool:
        return self._ended

    def handle(self, event: Event) -> list[Command]:
        if self._ended:
            return []
        match event:
            case Started(now):
                self._started = True
                self._last_turn_end = now
                return []
            case HumanSpeechStart(now):
                return self._on_speech_start(now)
            case HumanPartial(now, text):
                self._human_words = len(text.split())
                return self._maybe_interrupt(now)
            case HumanSpeechEnd(now):
                return self._on_speech_end(now)
            case TurnFinished(now, speaker_id):
                return self._on_turn_finished(now, speaker_id)
            case UserEnded():
                self._ended = True
                stop = [StopSpeaker(self._floor)] if self._floor not in (None, HUMAN_ID) else []
                return [*stop, EndSession("user_ended")]
            case Tick(now, candidates):
                return self._on_tick(now, candidates) if self._started else []
        return []

    def _on_speech_start(self, now: float) -> list[Command]:
        self._human_speaking = True
        self._human_since = now
        self._human_words = 0
        if self._invite and self._invite[0] == HUMAN_ID:
            self._invite = None
        if self._floor is None:
            self._floor = HUMAN_ID
            return [GiveFloor(HUMAN_ID)]
        return self._maybe_interrupt(now)

    def _on_speech_end(self, now: float) -> list[Command]:
        self._human_speaking = False
        if self._floor == HUMAN_ID:
            self._floor = None
            self._last_turn_end = now
        return []

    def _on_turn_finished(self, now: float, speaker_id: str) -> list[Command]:
        if self._floor != speaker_id:
            return []
        self._floor = None
        self._last_turn_end = now
        if speaker_id == MODERATOR_ID:
            if self._closing_since is not None and self._opened_close:
                self._ended = True
                return [EndSession("time_up")]
            if self._moderator_target:
                self._invite = (self._moderator_target, now)
        if self._human_speaking:
            self._floor = HUMAN_ID
            return [GiveFloor(HUMAN_ID)]
        return []

    def _maybe_interrupt(self, now: float) -> list[Command]:
        speaker = self._floor
        if (
            not self._human_speaking
            or speaker in (None, HUMAN_ID)
            or self._stop_requested
            or not self._style.human_always_wins
            or self._closing_since is not None
        ):
            return []
        long_enough = now - self._human_since >= self._style.interrupt_min_speech_s
        if long_enough or self._human_words >= self._style.interrupt_min_words:
            self._stop_requested = True
            return [StopSpeaker(speaker)]
        return []

    def _on_tick(self, now: float, candidates: Sequence[Candidate]) -> list[Command]:
        if not self._opened:
            self._opened = True
            return self._speak(ModeratorAction(kind="open", target_id=HUMAN_ID), now)
        if now >= self._duration_s or self._closing_since is not None:
            return self._closing(now)
        if self._floor is not None:
            return self._maybe_interrupt(now)
        if self._human_speaking:
            self._floor = HUMAN_ID
            return [GiveFloor(HUMAN_ID)]
        if now - self._last_turn_end < self._style.turn_gap_s:
            return []
        return self._fill_free_floor(now, candidates)

    def _fill_free_floor(self, now: float, candidates: Sequence[Candidate]) -> list[Command]:
        if not self._warned and self._duration_s - now <= self._mod.wrap_up_warning_s:
            self._warned = True
            return self._speak(ModeratorAction(kind="time_warning", target_id=HUMAN_ID), now)
        if self._invite:
            target, since = self._invite
            if target != HUMAN_ID:
                self._invite = None
                return self._give(target)
            if now - since < self._mod.invite_wait_s:
                return []
            self._invite = None
        gap_ok = now - self._last_interjection >= self._mod.min_gap_s
        last = self._transcript.last()
        if gap_ok and last and last.speaker_id not in (HUMAN_ID, MODERATOR_ID):
            redirect = self._moderator.hog_action(self._transcript, now)
            if redirect:
                return self._speak(redirect, now)
        pick = self._controller.next_speaker(candidates, self._transcript, now)
        if pick:
            return self._give(pick)
        if gap_ok and now - self._last_turn_end >= self._style.silence_before_moderator_s:
            return self._speak(self._moderator.step_in_action(self._transcript, now), now)
        return []

    def _closing(self, now: float) -> list[Command]:
        if self._closing_since is None:
            self._closing_since = now
            if self._floor not in (None, HUMAN_ID, MODERATOR_ID):
                return [StopSpeaker(self._floor)]
            return []
        if self._opened_close or self._floor == MODERATOR_ID:
            return []
        in_grace = now - self._closing_since < self._mod.closing_grace_s
        if self._floor not in (None, HUMAN_ID) or (self._human_speaking and in_grace):
            return []
        self._opened_close = True
        return self._speak(ModeratorAction(kind="close"), now)

    def _give(self, speaker_id: str) -> list[Command]:
        self._floor = speaker_id
        self._stop_requested = False
        return [GiveFloor(speaker_id)]

    def _speak(self, action: ModeratorAction, now: float) -> list[Command]:
        self._floor = MODERATOR_ID
        self._stop_requested = False
        self._moderator_target = action.target_id
        if action.kind not in _SCRIPTED:
            self._last_interjection = now
        return [ModeratorSpeak(action)]
