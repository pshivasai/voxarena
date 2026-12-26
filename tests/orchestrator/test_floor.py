import pytest

from config.catalog import load_catalog
from config.session import SessionConfig
from orchestrator.floor import (
    EndSession,
    FloorManager,
    GiveFloor,
    HumanPartial,
    HumanSpeechEnd,
    HumanSpeechStart,
    ModeratorSpeak,
    Started,
    StopSpeaker,
    Tick,
    TurnFinished,
    UserEnded,
)
from orchestrator.moderator import Moderator, ModeratorAction
from orchestrator.traffic import Candidate, TrafficController
from shared.participants import HUMAN_ID, MODERATOR_ID
from shared.transcript import Transcript, Utterance
from tests.fakes.llm import FakeLLM

CATALOG = load_catalog()
STYLE = CATALOG.styles["diplomatic"]
MOD = CATALOG.moderation
EAGER = [Candidate("agent-1", 0.9, True, 0.9, 0.7)]


class Harness:
    def __init__(self, session: SessionConfig) -> None:
        self.transcript = Transcript()
        self.floor = FloorManager(
            session,
            CATALOG,
            self.transcript,
            TrafficController(STYLE),
            Moderator(FakeLLM(), session, CATALOG),
        )

    def say(self, speaker: str, start: float, end: float) -> None:
        self.transcript.add(Utterance(speaker_id=speaker, text="point", start_s=start, end_s=end))

    def opened(self) -> None:
        """Start the session and play the moderator's opening."""
        self.floor.handle(Started(now=0))
        assert self.floor.handle(Tick(now=0.1)) == [
            ModeratorSpeak(ModeratorAction(kind="open", target_id=HUMAN_ID))
        ]
        self.floor.handle(TurnFinished(now=5, speaker_id=MODERATOR_ID))


@pytest.fixture
def h(session: SessionConfig) -> Harness:
    return Harness(session)


def test_session_opens_with_the_moderator_inviting_the_human(h: Harness) -> None:
    h.floor.handle(Started(now=0))
    assert h.floor.handle(Tick(now=0.1)) == [
        ModeratorSpeak(ModeratorAction(kind="open", target_id=HUMAN_ID))
    ]
    assert h.floor.floor == MODERATOR_ID
    assert h.floor.handle(Tick(now=1)) == []  # nothing while the moderator speaks


def test_agents_hold_back_while_the_human_is_invited_then_step_in(h: Harness) -> None:
    h.opened()
    assert h.floor.handle(Tick(now=6, candidates=EAGER)) == []
    after_wait = 5 + MOD.invite_wait_s + 0.1
    assert h.floor.handle(Tick(now=after_wait, candidates=EAGER)) == [GiveFloor("agent-1")]


def test_human_takes_a_free_floor_and_agent_replies_after_the_turn_gap(h: Harness) -> None:
    h.opened()
    assert h.floor.handle(HumanSpeechStart(now=6)) == [GiveFloor(HUMAN_ID)]
    assert h.floor.handle(HumanSpeechEnd(now=10)) == []
    h.say(HUMAN_ID, 6, 10)
    assert h.floor.floor is None
    assert h.floor.handle(Tick(now=10.1, candidates=EAGER)) == []  # inside the turn gap
    assert h.floor.handle(Tick(now=10 + STYLE.turn_gap_s, candidates=EAGER)) == [
        GiveFloor("agent-1")
    ]


def test_sustained_human_speech_stops_the_agent_once(h: Harness) -> None:
    h.opened()
    h.floor.handle(Tick(now=20, candidates=EAGER))  # agent-1 gets the floor
    assert h.floor.floor == "agent-1"

    assert h.floor.handle(HumanSpeechStart(now=21)) == []
    assert h.floor.handle(HumanPartial(now=21.2, text="but")) == []
    stop_at = 21 + STYLE.interrupt_min_speech_s
    assert h.floor.handle(Tick(now=stop_at)) == [StopSpeaker("agent-1")]
    assert h.floor.handle(Tick(now=stop_at + 0.1)) == []  # only once

    assert h.floor.handle(TurnFinished(now=22, speaker_id="agent-1")) == [GiveFloor(HUMAN_ID)]
    assert h.floor.floor == HUMAN_ID


def test_partial_with_enough_words_interrupts_immediately(h: Harness) -> None:
    h.opened()
    h.floor.handle(Tick(now=20, candidates=EAGER))
    h.floor.handle(HumanSpeechStart(now=21))
    assert h.floor.handle(HumanPartial(now=21.1, text="no wait")) == [StopSpeaker("agent-1")]


def test_backchannel_does_not_interrupt(h: Harness) -> None:
    h.opened()
    h.floor.handle(Tick(now=20, candidates=EAGER))
    h.floor.handle(HumanSpeechStart(now=21))
    h.floor.handle(HumanPartial(now=21.2, text="hmm"))
    assert h.floor.handle(HumanSpeechEnd(now=21.4)) == []
    assert h.floor.handle(Tick(now=23)) == []
    assert h.floor.floor == "agent-1"


def test_dead_air_brings_in_the_moderator(h: Harness) -> None:
    h.opened()  # invites the human at t=5
    invite_expires = 5 + MOD.invite_wait_s
    assert h.floor.handle(Tick(now=invite_expires - 0.5)) == []
    commands = h.floor.handle(Tick(now=invite_expires + 0.1))
    assert len(commands) == 1 and isinstance(commands[0], ModeratorSpeak)


def test_moderator_respects_min_gap_between_interjections(h: Harness) -> None:
    h.opened()  # scripted lines (open, time warning, close) don't count toward the gap
    first_at = 5 + MOD.invite_wait_s + 0.1
    assert h.floor.handle(Tick(now=first_at)) != []
    h.floor.handle(TurnFinished(now=first_at + 3, speaker_id=MODERATOR_ID))
    h.floor.handle(HumanSpeechStart(now=first_at + 4))
    h.floor.handle(HumanSpeechEnd(now=first_at + 6))
    h.say(HUMAN_ID, first_at + 4, first_at + 6)
    quiet_again = first_at + 6 + STYLE.silence_before_moderator_s + 1
    assert quiet_again < first_at + MOD.min_gap_s
    assert h.floor.handle(Tick(now=quiet_again)) == []
    assert h.floor.handle(Tick(now=first_at + MOD.min_gap_s + 0.1)) != []


def test_moderator_invite_to_an_agent_hands_it_the_floor(h: Harness) -> None:
    h.opened()
    h.say(HUMAN_ID, 6, 60)  # human talks; agents silent for a long time
    h.floor.handle(HumanSpeechStart(now=6))
    h.floor.handle(HumanSpeechEnd(now=60))
    [command] = h.floor.handle(Tick(now=60 + STYLE.silence_before_moderator_s + 0.1))
    assert command == ModeratorSpeak(ModeratorAction(kind="invite", target_id="agent-1"))
    assert h.floor.handle(TurnFinished(now=70, speaker_id=MODERATOR_ID)) == []
    assert h.floor.handle(Tick(now=70 + STYLE.turn_gap_s)) == [GiveFloor("agent-1")]


def test_floor_hog_is_redirected(h: Harness) -> None:
    h.opened()
    h.say(HUMAN_ID, 6, 10)
    h.say("agent-3", 10, 14)
    assert h.floor.handle(Tick(now=14, candidates=EAGER)) == [GiveFloor("agent-1")]
    h.say("agent-1", 14, 75)
    h.floor.handle(TurnFinished(now=75, speaker_id="agent-1"))
    [command] = h.floor.handle(Tick(now=75 + STYLE.turn_gap_s, candidates=EAGER))
    assert command == ModeratorSpeak(ModeratorAction(kind="redirect", target_id="agent-2"))


def test_time_warning_near_the_end(h: Harness, session: SessionConfig) -> None:
    h.opened()
    end = session.duration_minutes * 60
    warn_at = end - MOD.wrap_up_warning_s
    assert h.floor.handle(Tick(now=warn_at + 0.1)) == [
        ModeratorSpeak(ModeratorAction(kind="time_warning", target_id=HUMAN_ID))
    ]


def test_time_up_stops_the_agent_then_closes_and_ends(h: Harness, session: SessionConfig) -> None:
    h.opened()
    end = session.duration_minutes * 60
    h.floor.handle(Tick(now=end - MOD.wrap_up_warning_s))  # warning
    h.floor.handle(TurnFinished(now=end - 50, speaker_id=MODERATOR_ID))
    h.floor.handle(Tick(now=end - 30, candidates=EAGER))  # agent-1 talking at time-up
    assert h.floor.floor == "agent-1"

    assert h.floor.handle(Tick(now=end)) == [StopSpeaker("agent-1")]
    h.floor.handle(TurnFinished(now=end + 1, speaker_id="agent-1"))
    assert h.floor.handle(Tick(now=end + 1.1)) == [ModeratorSpeak(ModeratorAction(kind="close"))]
    assert h.floor.handle(TurnFinished(now=end + 4, speaker_id=MODERATOR_ID)) == [
        EndSession("time_up")
    ]
    assert h.floor.handle(Tick(now=end + 5)) == []


def test_time_up_gives_a_speaking_human_a_short_grace(h: Harness, session: SessionConfig) -> None:
    h.opened()
    end = session.duration_minutes * 60
    h.floor.handle(Tick(now=end - MOD.wrap_up_warning_s))
    h.floor.handle(TurnFinished(now=end - 50, speaker_id=MODERATOR_ID))
    h.floor.handle(HumanSpeechStart(now=end - 5))
    assert h.floor.handle(Tick(now=end)) == []
    assert h.floor.handle(Tick(now=end + MOD.closing_grace_s + 0.1)) == [
        ModeratorSpeak(ModeratorAction(kind="close"))
    ]


def test_user_ending_stops_the_speaker_and_ends(h: Harness) -> None:
    h.opened()
    h.floor.handle(Tick(now=20, candidates=EAGER))
    assert h.floor.handle(UserEnded(now=21)) == [StopSpeaker("agent-1"), EndSession("user_ended")]


def test_turn_finished_for_someone_without_the_floor_is_ignored(h: Harness) -> None:
    h.opened()
    h.floor.handle(Tick(now=20, candidates=EAGER))
    assert h.floor.handle(TurnFinished(now=21, speaker_id="agent-2")) == []
    assert h.floor.floor == "agent-1"


def test_nothing_happens_before_start(h: Harness) -> None:
    assert h.floor.handle(Tick(now=1, candidates=EAGER)) == []
