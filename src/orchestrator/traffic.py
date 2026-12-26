"""Traffic controller: picks the next speaker in milliseconds with deterministic rules.

The LLM never runs here. Urges and drafts come from the background drafter (ADR-002).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from agents.drafter import Draft
from config.catalog import Catalog, StyleSpec
from config.session import SessionConfig
from shared.participants import HUMAN_ID
from shared.transcript import Transcript


@dataclass(frozen=True)
class Candidate:
    agent_id: str
    urge: float
    has_draft: bool
    aggression: float
    participation: float


def candidates_from(
    session: SessionConfig, catalog: Catalog, drafts: Mapping[str, Draft], transcript_len: int
) -> list[Candidate]:
    """A draft counts as ready only if it was written after the latest utterance."""
    candidates = []
    for agent in session.agents:
        draft = drafts.get(agent.id)
        if draft is None:
            continue
        participation = (
            catalog.presets[agent.preset].base_participation
            + catalog.personalities[agent.personality].participation_shift
        )
        candidates.append(
            Candidate(
                agent_id=agent.id,
                urge=draft.urge,
                has_draft=bool(draft.text) and draft.transcript_len == transcript_len,
                aggression=agent.aggression,
                participation=min(1.0, max(0.0, participation)),
            )
        )
    return candidates


class TrafficController:
    def __init__(self, style: StyleSpec) -> None:
        self._style = style

    def next_speaker(
        self,
        candidates: Sequence[Candidate],
        transcript: Transcript,
        now_s: float,
        *,
        human_bidding: bool = False,
    ) -> str | None:
        """Who speaks next: HUMAN_ID, an agent id, or None if no agent should speak."""
        if human_bidding and self._style.human_always_wins:
            return HUMAN_ID
        eligible = [
            c for c in candidates if c.has_draft and c.urge >= self._style.min_urge_to_speak
        ]
        last = transcript.last()
        others = [c for c in eligible if last is None or c.agent_id != last.speaker_id]
        pool = others or eligible
        if not pool:
            return None
        best = min(pool, key=lambda c: (-self.score(c, transcript, now_s), c.agent_id))
        return best.agent_id

    def score(self, candidate: Candidate, transcript: Transcript, now_s: float) -> float:
        w = self._style.weights
        window = self._style.floor_window_s
        since_window = now_s - window
        total = transcript.total_speaking_time(since_window)
        share = transcript.speaking_time(candidate.agent_id, since_window) / total if total else 0
        last_spoke = transcript.last_spoke_at(candidate.agent_id)
        quiet_for = window if last_spoke is None else min(now_s - last_spoke, window)
        return (
            w.urge * candidate.urge
            + w.aggression * candidate.aggression
            + w.participation * candidate.participation
            + w.time_since_spoke * quiet_for / window
            - w.floor_share * share
        )
