"""Measured statistics from the transcript: talk time, turns, pace, fillers, interruptions."""

import re
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from config.session import SessionConfig
from evaluation.report import ParticipantStats
from shared.participants import HUMAN_ID, MODERATOR_ID
from shared.transcript import Utterance

DATA = Path(__file__).parent / "data"


class MetricSpec(BaseModel):
    key: str
    label: str
    description: str = ""


class ScoringSpec(BaseModel):
    attempts: list[str]
    """Models tried in order until one returns a valid evaluation."""
    max_tokens: int


class MetricSpecs(BaseModel):
    user_metrics: list[MetricSpec]
    agent_metrics: list[MetricSpec]
    fillers: list[str]
    scoring: ScoringSpec


@cache
def load_metric_specs() -> MetricSpecs:
    return MetricSpecs(**yaml.safe_load((DATA / "metrics.yaml").read_text()))


def count_fillers(text: str, fillers: Sequence[str]) -> int:
    pattern = r"\b(" + "|".join(re.escape(f) for f in fillers) + r")\b"
    return len(re.findall(pattern, text, flags=re.IGNORECASE))


def compute_stats(
    transcript: Sequence[Utterance], session: SessionConfig
) -> list[ParticipantStats]:
    """Stats for the user and every agent (the moderator is left out)."""
    names = session.names()
    ids = [HUMAN_ID, *(a.id for a in session.agents)]
    spoken = [u for u in transcript if u.speaker_id != MODERATOR_ID]
    total_time = sum(_duration(u) for u in spoken)
    first = spoken[0].speaker_id if spoken else None
    fillers = load_metric_specs().fillers
    return [
        _stats_for(pid, names[pid], transcript, total_time, first == pid, fillers) for pid in ids
    ]


def _stats_for(
    pid: str,
    name: str,
    transcript: Sequence[Utterance],
    total_time: float,
    spoke_first: bool,
    fillers: Sequence[str],
) -> ParticipantStats:
    own = [u for u in transcript if u.speaker_id == pid]
    words = sum(len(u.text.split()) for u in own)
    talk_time = sum(_duration(u) for u in own)
    filler_count = sum(count_fillers(u.text, fillers) for u in own)
    interruptions = sum(
        1
        for before, after in zip(transcript, transcript[1:], strict=False)
        if before.interrupted and after.speaker_id == pid
    )
    return ParticipantStats(
        participant_id=pid,
        name=name,
        turns=len(own),
        words=words,
        talk_time_s=round(talk_time, 1),
        talk_share=talk_time / total_time if total_time else 0.0,
        words_per_minute=words / (talk_time / 60) if talk_time >= 1 else 0.0,
        filler_count=filler_count,
        fillers_per_100_words=100 * filler_count / words if words else 0.0,
        interruptions_made=interruptions,
        times_interrupted=sum(1 for u in own if u.interrupted),
        spoke_first=spoke_first,
    )


def _duration(utterance: Utterance) -> float:
    return max(0.0, utterance.end_s - utterance.start_s)
