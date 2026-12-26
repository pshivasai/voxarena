import json
from datetime import UTC, datetime
from typing import Any

import pytest

from config.session import SessionConfig
from evaluation.scorer import Scorer
from shared.errors import ProviderError
from shared.transcript import Utterance
from tests.fakes.llm import FakeLLM

KEYS = [
    "clarity",
    "relevance",
    "reasoning",
    "leadership",
    "listening",
    "participation",
    "confidence",
]
AGENT_KEYS = [
    "relevance",
    "position_consistency",
    "personality_adherence",
    "reasoning",
    "participation",
    "responsiveness",
]

TRANSCRIPT = [
    Utterance(speaker_id="moderator", text="Priya, start us off?", start_s=0, end_s=3),
    Utterance(
        speaker_id="user",
        text="AI creates jobs, like computers did in the nineties.",
        start_s=4,
        end_s=9,
    ),
    Utterance(speaker_id="agent-1", text="That analogy fails, Priya.", start_s=10, end_s=12),
    Utterance(
        speaker_id="user",
        text="New industries always appear, look at app developers.",
        start_s=13,
        end_s=18,
    ),
]


def reply(**overrides: Any) -> str:
    body: dict[str, Any] = {
        "summary": "You opened confidently.",
        "strengths": ["Opened the discussion"],
        "improvements": ["Back claims with data"],
        "metrics": [
            {
                "key": k,
                "score": 7,
                "explanation": f"{k} ok",
                "evidence": [{"line": 1, "quote": "like computers did in the nineties"}],
                "suggestion": f"improve {k}",
            }
            for k in KEYS
        ],
        "agents": [{"id": "agent-1", "scores": {k: 8 for k in AGENT_KEYS}, "note": "Sharp."}],
        "ranking": [
            {"id": "agent-1", "score": 8, "reason": "Specific"},
            {"id": "user", "score": 7, "reason": "Good opener"},
            {"id": "agent-2", "score": 3, "reason": "Quiet"},
        ],
    }
    body.update(overrides)
    return json.dumps(body)


def scorer(llm: FakeLLM) -> Scorer:
    return Scorer(llm, clock=lambda: datetime(2026, 12, 26, tzinfo=UTC))


async def test_builds_report_from_llm_json(session: SessionConfig) -> None:
    llm = FakeLLM(replies=[reply()])

    report = await scorer(llm).evaluate(session, TRANSCRIPT)

    assert report.ai_available
    assert report.overall_score == 7.0
    assert [m.key for m in report.metrics] == KEYS
    assert report.metrics[0].label == "Communication clarity"
    assert report.metrics[0].evidence[0].line == 1
    assert [r.participant_id for r in report.ranking] == ["agent-1", "user", "agent-2"]
    assert report.ranking[1].name == "Priya"
    assert report.agent_reviews[0].name == session.agents[0].name
    assert {s.participant_id for s in report.stats} == {"user", "agent-1", "agent-2", "agent-3"}
    call = llm.calls[0]
    assert call.model == "sarvam-105b-conversations"
    assert call.json_schema is None  # Sarvam's structured output degrades this large schema
    assert "[1] Priya: AI creates jobs" in call.prompt
    assert "words per minute" in call.prompt
    assert '"key": "clarity"' in call.prompt  # the JSON shape is spelled out in the prompt


async def test_json_wrapped_in_prose_or_code_fences_is_parsed(session: SessionConfig) -> None:
    wrapped = "Here is the evaluation:\n```json\n" + reply() + "\n```"
    report = await scorer(FakeLLM(replies=[wrapped])).evaluate(session, TRANSCRIPT)
    assert report.ai_available and len(report.metrics) == 7


@pytest.mark.parametrize("field", ["explanation", "suggestion"])
async def test_blank_metric_text_is_invalid(session: SessionConfig, field: str) -> None:
    metrics = json.loads(reply())["metrics"]
    metrics[2][field] = "  "
    llm = FakeLLM(replies=[reply(metrics=metrics), reply()])
    await scorer(llm).evaluate(session, TRANSCRIPT)
    assert len(llm.calls) == 2


async def test_blank_summary_is_invalid(session: SessionConfig) -> None:
    llm = FakeLLM(replies=[reply(summary=""), reply()])
    report = await scorer(llm).evaluate(session, TRANSCRIPT)
    assert len(llm.calls) == 2
    assert report.summary == "You opened confidently."


async def test_evidence_that_is_not_the_users_own_words_is_dropped(session: SessionConfig) -> None:
    metrics = json.loads(reply())["metrics"]
    metrics[0]["evidence"] = [
        {"line": 2, "quote": "That analogy fails"},  # an agent's line
        {"line": 3, "quote": "something never said"},  # not in the line
        {"line": 99, "quote": "out of range"},
        {"line": 3, "quote": "new industries ALWAYS appear"},  # case/punctuation-insensitive match
    ]
    report = await scorer(FakeLLM(replies=[reply(metrics=metrics)])).evaluate(session, TRANSCRIPT)
    assert [e.line for e in report.metrics[0].evidence] == [3]


async def test_scores_are_clamped(session: SessionConfig) -> None:
    metrics = json.loads(reply())["metrics"]
    metrics[0]["score"] = 12
    metrics[1]["score"] = -3
    report = await scorer(FakeLLM(replies=[reply(metrics=metrics)])).evaluate(session, TRANSCRIPT)
    assert (report.metrics[0].score, report.metrics[1].score) == (10, 0)


async def test_unknown_participants_are_ignored(session: SessionConfig) -> None:
    body = reply(
        agents=[{"id": "agent-9", "scores": {}, "note": "?"}],
        ranking=[
            {"id": "user", "score": 7, "reason": "ok"},
            {"id": "ghost", "score": 9, "reason": "?"},
        ],
    )
    report = await scorer(FakeLLM(replies=[body])).evaluate(session, TRANSCRIPT)
    assert report.agent_reviews == []
    assert [r.participant_id for r in report.ranking] == ["user"]


async def test_invalid_reply_is_retried(session: SessionConfig) -> None:
    llm = FakeLLM(replies=["not json", reply()])
    report = await scorer(llm).evaluate(session, TRANSCRIPT)
    assert report.ai_available
    assert len(llm.calls) == 2


async def test_missing_metrics_count_as_invalid(session: SessionConfig) -> None:
    partial = reply(metrics=json.loads(reply())["metrics"][:3])
    llm = FakeLLM(replies=[partial, reply()])
    report = await scorer(llm).evaluate(session, TRANSCRIPT)
    assert len(report.metrics) == 7


async def test_falls_back_to_stats_only_when_every_attempt_fails(session: SessionConfig) -> None:
    llm = FakeLLM(replies=[ProviderError("down"), "garbage", ProviderError("empty")])

    report = await scorer(llm).evaluate(session, TRANSCRIPT)

    assert not report.ai_available
    assert report.overall_score is None
    assert report.metrics == []
    assert report.stats
    assert len(llm.calls) == 3


async def test_user_who_never_spoke_gets_a_report_without_an_llm_call(
    session: SessionConfig,
) -> None:
    llm = FakeLLM()
    report = await scorer(llm).evaluate(session, [TRANSCRIPT[0], TRANSCRIPT[2]])
    assert llm.calls == []
    assert "didn't speak" in report.summary
    assert report.overall_score == 0
    assert all(m.score == 0 for m in report.metrics)


@pytest.mark.parametrize("bad_score", ["seven", None])
async def test_non_numeric_scores_are_invalid(session: SessionConfig, bad_score: object) -> None:
    metrics = json.loads(reply())["metrics"]
    metrics[0]["score"] = bad_score
    llm = FakeLLM(replies=[reply(metrics=metrics), reply()])
    report = await scorer(llm).evaluate(session, TRANSCRIPT)
    assert len(llm.calls) == 2
    assert report.metrics[0].score == 7


async def test_line_numbers_given_as_strings_are_accepted(session: SessionConfig) -> None:
    metrics = json.loads(reply())["metrics"]
    metrics[0]["evidence"] = [
        {"line": "3", "quote": "look at app developers"},
        {"line": "x", "quote": "?"},
    ]
    report = await scorer(FakeLLM(replies=[reply(metrics=metrics)])).evaluate(session, TRANSCRIPT)
    assert [e.line for e in report.metrics[0].evidence] == [3]


async def test_numeric_string_scores_are_accepted(session: SessionConfig) -> None:
    metrics = json.loads(reply())["metrics"]
    metrics[0]["score"] = "8"
    llm = FakeLLM(replies=[reply(metrics=metrics)])
    report = await scorer(llm).evaluate(session, TRANSCRIPT)
    assert len(llm.calls) == 1
    assert report.metrics[0].score == 8
