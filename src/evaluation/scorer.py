"""Builds the evaluation report: measured stats plus an evidence-checked AI assessment."""

import json
import logging
import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from config.session import SessionConfig
from evaluation.metrics import MetricSpecs, compute_stats, load_metric_specs
from evaluation.report import (
    AgentReview,
    Evidence,
    MetricScore,
    ParticipantStats,
    RankEntry,
    Report,
)
from shared.errors import ProviderError
from shared.llm import ChatMessage, LLMClient
from shared.participants import HUMAN_ID
from shared.prompts import render
from shared.transcript import Utterance

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"


class InvalidEvaluation(ValueError):
    """The model's reply could not be turned into a trustworthy report."""


class Scorer:
    def __init__(
        self,
        llm: LLMClient,
        specs: MetricSpecs | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._llm = llm
        self._specs = specs or load_metric_specs()
        self._clock = clock

    async def evaluate(self, session: SessionConfig, transcript: Sequence[Utterance]) -> Report:
        stats = compute_stats(transcript, session)
        if not any(u.speaker_id == HUMAN_ID for u in transcript):
            return self._silent_report(stats)
        prompt = self._prompt(session, transcript, stats)
        for model in self._specs.scoring.attempts:
            try:
                reply = await self._llm.complete(
                    [ChatMessage(role="user", content=prompt)],
                    model=model,
                    max_tokens=self._specs.scoring.max_tokens,
                )
                return self._report(_extract_json(reply), session, transcript, stats)
            except (ProviderError, InvalidEvaluation, ValueError, KeyError, TypeError) as exc:
                log.warning("Evaluation attempt with %s failed: %s", model, exc)
        return Report(
            generated_at=self._clock(),
            ai_available=False,
            overall_score=None,
            summary=(
                "The AI evaluation couldn't be generated right now. "
                "Your measured stats are below; try generating the report again later."
            ),
            stats=stats,
        )

    # --- prompt ------------------------------------------------------------------------

    def _prompt(
        self,
        session: SessionConfig,
        transcript: Sequence[Utterance],
        stats: list[ParticipantStats],
    ) -> str:
        names = session.names()
        return render(
            PROMPTS / "evaluate.md",
            user=session.user_name,
            topic=session.topic.title,
            user_stance=session.user_stance,
            agents="\n".join(
                f"- {a.name} (id {a.id}): {a.preset}, {a.personality}, "
                f"aggression {a.aggression:.1f}, stance {a.stance}"
                for a in session.agents
            ),
            stats="\n".join(_describe(s) for s in stats),
            transcript="\n".join(
                f"[{i}] {names.get(u.speaker_id, u.speaker_id)}: {u.text}"
                + (" [cut off]" if u.interrupted else "")
                for i, u in enumerate(transcript)
            ),
            metrics="\n".join(
                f"- {m.key} ({m.label}): {m.description}" for m in self._specs.user_metrics
            ),
            agent_metrics=", ".join(m.key for m in self._specs.agent_metrics),
            shape=self._shape(session),
        )

    def _shape(self, session: SessionConfig) -> str:
        """An example of the reply JSON, written into the prompt."""
        metric = {
            "key": self._specs.user_metrics[0].key,
            "score": "<1-10>",
            "explanation": "<why>",
            "evidence": [{"line": "<line number>", "quote": "<exact words from that line>"}],
            "suggestion": "<one concrete tip>",
        }
        agent_id = session.agents[0].id
        shape = {
            "summary": "<2-3 sentences>",
            "strengths": ["<strength>"],
            "improvements": ["<improvement>"],
            "metrics": [metric],
            "agents": [
                {
                    "id": agent_id,
                    "scores": {m.key: "<1-10>" for m in self._specs.agent_metrics},
                    "note": "<one sentence>",
                }
            ],
            "ranking": [{"id": "user", "score": "<1-10>", "reason": "<one line>"}],
        }
        return json.dumps(shape)

    # --- reply -> report ---------------------------------------------------------------

    def _report(
        self,
        data: dict[str, Any],
        session: SessionConfig,
        transcript: Sequence[Utterance],
        stats: list[ParticipantStats],
    ) -> Report:
        metrics = self._metrics(data.get("metrics"), transcript)
        summary = str(data.get("summary", "")).strip()
        if not summary:
            raise InvalidEvaluation("summary is blank")
        names = session.names()
        return Report(
            generated_at=self._clock(),
            ai_available=True,
            overall_score=round(sum(m.score for m in metrics) / len(metrics), 1),
            summary=summary,
            strengths=[str(s) for s in data.get("strengths", [])][:5],
            improvements=[str(s) for s in data.get("improvements", [])][:5],
            metrics=metrics,
            stats=stats,
            agent_reviews=self._agent_reviews(data.get("agents", []), session),
            ranking=_ranking(data.get("ranking", []), names),
        )

    def _metrics(self, raw: Any, transcript: Sequence[Utterance]) -> list[MetricScore]:
        if not isinstance(raw, list):
            raise InvalidEvaluation("metrics missing")
        by_key = {m.get("key"): m for m in raw if isinstance(m, dict)}
        missing = [s.key for s in self._specs.user_metrics if s.key not in by_key]
        if missing:
            raise InvalidEvaluation(f"metrics missing: {missing}")
        return [
            MetricScore(
                key=spec.key,
                label=spec.label,
                score=_score(by_key[spec.key].get("score")),
                explanation=_required_text(by_key[spec.key], "explanation"),
                evidence=_verified(by_key[spec.key].get("evidence", []), transcript),
                suggestion=_required_text(by_key[spec.key], "suggestion"),
            )
            for spec in self._specs.user_metrics
        ]

    def _agent_reviews(self, raw: Any, session: SessionConfig) -> list[AgentReview]:
        agents = {a.id: a for a in session.agents}
        keys = [m.key for m in self._specs.agent_metrics]
        reviews = []
        for item in raw if isinstance(raw, list) else []:
            agent = agents.get(str(item.get("id"))) if isinstance(item, dict) else None
            if agent is None:
                continue
            scores = item.get("scores") or {}
            reviews.append(
                AgentReview(
                    agent_id=agent.id,
                    name=agent.name,
                    scores={k: _score(scores[k]) for k in keys if k in scores},
                    note=str(item.get("note", "")).strip(),
                )
            )
        return reviews

    def _silent_report(self, stats: list[ParticipantStats]) -> Report:
        return Report(
            generated_at=self._clock(),
            ai_available=False,
            overall_score=0,
            summary=(
                "You didn't speak during this discussion, so there's nothing to assess yet. "
                "Turn on your mic and join in next time."
            ),
            metrics=[
                MetricScore(
                    key=spec.key,
                    label=spec.label,
                    score=0,
                    explanation="No contributions to assess.",
                    suggestion="Speak up: even one clear point early on makes a difference.",
                )
                for spec in self._specs.user_metrics
            ],
            stats=stats,
        )


def _describe(s: ParticipantStats) -> str:
    return (
        f"- {s.name}: {s.turns} turns, {s.words} words, {s.talk_time_s:.0f} s talking "
        f"({s.talk_share:.0%} of talk time), {s.words_per_minute:.0f} words per minute, "
        f"{s.filler_count} filler words, interrupted others {s.interruptions_made}x, "
        f"was interrupted {s.times_interrupted}x" + (", spoke first" if s.spoke_first else "")
    )


def _extract_json(reply: str) -> dict[str, Any]:
    """Parse the first JSON object in the reply, ignoring prose or code fences around it."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        raise InvalidEvaluation("no JSON object in reply")
    data = json.loads(reply[start : end + 1])
    if not isinstance(data, dict):
        raise InvalidEvaluation("reply is not a JSON object")
    return data


def _required_text(item: dict[str, Any], field: str) -> str:
    text = str(item.get(field) or "").strip()
    if not text:
        raise InvalidEvaluation(f"{field} is blank")
    return text


def _score(value: Any) -> int:
    if isinstance(value, str):
        try:
            value = float(value.strip())
        except ValueError:
            raise InvalidEvaluation(f"score is not a number: {value!r}") from None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise InvalidEvaluation(f"score is not a number: {value!r}")
    return int(min(10, max(0, round(value))))


def _normalize(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def _verified(raw: Any, transcript: Sequence[Utterance]) -> list[Evidence]:
    """Keep only quotes that really appear in one of the user's own lines."""
    kept = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        line, quote = _as_int(item.get("line")), str(item.get("quote", "")).strip()
        if line is None or not 0 <= line < len(transcript) or not quote:
            continue
        utterance = transcript[line]
        if utterance.speaker_id == HUMAN_ID and _normalize(quote) in _normalize(utterance.text):
            kept.append(Evidence(line=line, quote=quote))
    return kept[:2]


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _ranking(raw: Any, names: dict[str, str]) -> list[RankEntry]:
    entries = []
    for item in raw if isinstance(raw, list) else []:
        pid = item.get("id") if isinstance(item, dict) else None
        if pid not in names or pid == "moderator":
            continue
        try:
            score = float(min(10, max(0, float(item.get("score", 0)))))
        except (TypeError, ValueError):
            continue
        entries.append(
            RankEntry(
                participant_id=pid,
                name=names[pid],
                score=score,
                reason=str(item.get("reason", "")),
            )
        )
    return sorted(entries, key=lambda e: -e.score)
