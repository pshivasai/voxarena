import pytest

from agents.drafter import Draft
from config.catalog import StyleSpec, load_catalog
from orchestrator.traffic import Candidate, TrafficController, candidates_from
from shared.participants import HUMAN_ID
from shared.transcript import Transcript, Utterance

NOW = 100.0


@pytest.fixture
def style() -> StyleSpec:
    return load_catalog().styles["diplomatic"]


def cand(
    agent_id: str,
    urge: float = 0.6,
    aggression: float = 0.5,
    participation: float = 0.6,
    has_draft: bool = True,
) -> Candidate:
    return Candidate(agent_id, urge, has_draft, aggression, participation)


def transcript(*turns: tuple[str, float, float]) -> Transcript:
    t = Transcript()
    for speaker, start, end in turns:
        t.add(Utterance(speaker_id=speaker, text="...", start_s=start, end_s=end))
    return t


def test_highest_urge_wins_when_all_else_equal(style: StyleSpec) -> None:
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=0.4), cand("agent-2", urge=0.9)], Transcript(), NOW
    )
    assert pick == "agent-2"


def test_floor_hog_loses_to_a_slightly_less_eager_agent(style: StyleSpec) -> None:
    t = transcript(("agent-1", 20, 80), ("agent-2", 80, 82), ("user", 82, 97))
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=0.8), cand("agent-2", urge=0.7)], t, NOW
    )
    assert pick == "agent-2"


def test_last_speaker_cannot_go_twice_if_someone_else_will(style: StyleSpec) -> None:
    t = transcript(("user", 0, 5), ("agent-1", 5, 10))
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=1.0), cand("agent-2", urge=0.3)], t, NOW
    )
    assert pick == "agent-2"


def test_last_speaker_may_continue_when_nobody_else_will(style: StyleSpec) -> None:
    t = transcript(("user", 0, 5), ("agent-1", 5, 10))
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=0.9), cand("agent-2", urge=0.0)], t, NOW
    )
    assert pick == "agent-1"


def test_agents_without_a_draft_or_enough_urge_stay_quiet(style: StyleSpec) -> None:
    controller = TrafficController(style)
    quiet = [cand("agent-1", has_draft=False, urge=1.0), cand("agent-2", urge=0.1)]
    assert controller.next_speaker(quiet, Transcript(), NOW) is None
    assert controller.next_speaker([], Transcript(), NOW) is None


def test_human_bid_always_wins_in_diplomatic_style(style: StyleSpec) -> None:
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=1.0)], Transcript(), NOW, human_bidding=True
    )
    assert pick == HUMAN_ID


def test_aggression_tips_a_close_call(style: StyleSpec) -> None:
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=0.6, aggression=0.1), cand("agent-2", urge=0.6, aggression=0.9)],
        Transcript(),
        NOW,
    )
    assert pick == "agent-2"


def test_ties_break_deterministically_by_id(style: StyleSpec) -> None:
    pick = TrafficController(style).next_speaker(
        [cand("agent-2"), cand("agent-1")], Transcript(), NOW
    )
    assert pick == "agent-1"


def test_agent_quiet_for_long_gets_priority(style: StyleSpec) -> None:
    t = transcript(("agent-1", 5, 10), ("agent-2", 92, 95), ("user", 95, 99))
    pick = TrafficController(style).next_speaker(
        [cand("agent-1", urge=0.6), cand("agent-2", urge=0.65)], t, NOW
    )
    assert pick == "agent-1"


def test_candidates_from_drafts_combines_preset_and_personality(session) -> None:  # type: ignore[no-untyped-def]
    catalog = load_catalog()
    drafts = {
        "agent-1": Draft("agent-1", 0.8, "I disagree.", 1),
        "agent-2": Draft("agent-2", 0.3, "", 1),
    }
    cands = {c.agent_id: c for c in candidates_from(session, catalog, drafts, transcript_len=1)}

    assert cands["agent-1"].has_draft and cands["agent-1"].urge == 0.8
    assert cands["agent-1"].aggression == session.agents[0].aggression
    beginner_passive = (
        catalog.presets["beginner"].base_participation
        + catalog.personalities["passive"].participation_shift
    )
    assert cands["agent-2"].participation == pytest.approx(beginner_passive)
    assert not cands["agent-2"].has_draft
    assert "agent-3" not in cands  # no draft yet


def test_drafts_written_before_the_latest_utterance_are_not_ready(session) -> None:  # type: ignore[no-untyped-def]
    drafts = {"agent-1": Draft("agent-1", 0.8, "Old point.", 1)}
    [stale] = candidates_from(session, load_catalog(), drafts, transcript_len=2)
    assert not stale.has_draft
