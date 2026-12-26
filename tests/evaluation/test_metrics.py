import pytest

from config.session import SessionConfig
from evaluation.metrics import compute_stats, count_fillers, load_metric_specs
from shared.transcript import Utterance


def utt(speaker: str, text: str, start: float, end: float, cut: bool = False) -> Utterance:
    return Utterance(speaker_id=speaker, text=text, start_s=start, end_s=end, interrupted=cut)


TRANSCRIPT = [
    utt("moderator", "Welcome. Priya, start us off?", 0, 4),
    utt("user", "Um, I think AI creates jobs, you know, like computers did.", 5, 11),
    utt("agent-1", "That analogy fails because automation is faster now and", 12, 16, cut=True),
    utt("user", "Basically the data says otherwise.", 16, 19),
    utt("agent-2", "I agree with Priya.", 20, 22),
]


def test_stats_per_participant(session: SessionConfig) -> None:
    stats = {s.participant_id: s for s in compute_stats(TRANSCRIPT, session)}

    user = stats["user"]
    assert user.name == "Priya"
    assert user.turns == 2
    assert user.words == 16
    assert user.talk_time_s == 9
    assert user.words_per_minute == pytest.approx(16 / 9 * 60)
    assert user.filler_count == 3  # um, you know, basically
    assert user.interruptions_made == 1
    assert user.spoke_first
    assert user.talk_share == pytest.approx(9 / 15)

    dev = stats["agent-1"]
    assert dev.times_interrupted == 1
    assert not dev.spoke_first
    assert stats["agent-3"].turns == 0  # silent agents are still listed
    assert "moderator" not in stats


def test_empty_transcript_gives_zeroes(session: SessionConfig) -> None:
    stats = compute_stats([], session)
    assert all(s.turns == 0 and s.words_per_minute == 0 and s.talk_share == 0 for s in stats)
    assert not any(s.spoke_first for s in stats)


def test_count_fillers_matches_whole_words_only() -> None:
    fillers = load_metric_specs().fillers
    assert count_fillers("Umbrella actually hmm, I mean... humming", fillers) == 3


def test_metric_specs_cover_the_prd() -> None:
    specs = load_metric_specs()
    assert [m.key for m in specs.user_metrics] == [
        "clarity",
        "relevance",
        "reasoning",
        "leadership",
        "listening",
        "participation",
        "confidence",
    ]
    assert len(specs.agent_metrics) == 6
