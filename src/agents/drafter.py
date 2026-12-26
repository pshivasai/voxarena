"""Background drafting: keeps each agent's urge to speak and a short ready-to-say draft."""

import asyncio
import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from agents.persona import build_persona, describe
from agents.text import clean_spoken
from config.catalog import Catalog
from config.session import AgentConfig, SessionConfig
from shared.errors import ProviderError
from shared.llm import ChatMessage, LLMClient
from shared.prompts import render
from shared.transcript import Transcript, format_for_prompt

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"
NEUTRAL_URGE = 0.5

_URGE_SCHEMA = {
    "type": "object",
    "properties": {
        "agents": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"id": {"type": "string"}, "urge": {"type": "number"}},
                "required": ["id", "urge"],
            },
        }
    },
    "required": ["agents"],
}


@dataclass(frozen=True)
class Draft:
    agent_id: str
    urge: float
    text: str
    transcript_len: int
    """How many utterances the draft had seen when it was written."""


class Drafter:
    def __init__(
        self,
        llm: LLMClient,
        session: SessionConfig,
        catalog: Catalog,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._llm = llm
        self._session = session
        self._catalog = catalog
        self._spec = catalog.drafting
        self._clock = clock
        self._drafts: dict[str, Draft] = {}
        self._last_refresh: dict[str, float] = {}

    @property
    def drafts(self) -> Mapping[str, Draft]:
        return dict(self._drafts)

    def take(self, agent_id: str) -> Draft | None:
        return self._drafts.pop(agent_id, None)

    async def draft_now(self, agent_id: str, transcript: Transcript) -> Draft:
        """Write a draft immediately, e.g. when the moderator calls on this agent."""
        agent = self._session.agent(agent_id)
        text = await self._draft(agent, transcript)
        return Draft(agent_id, self._previous_urge(agent_id), text, len(transcript))

    async def refresh(
        self, transcript: Transcript, *, speaking_id: str | None = None, force: bool = False
    ) -> Mapping[str, Draft]:
        """Re-score and re-draft. `force` skips the per-agent throttle (use on new utterances)."""
        due = self._due_agents(speaking_id, force)
        if not due:
            return self.drafts
        for agent in due:
            self._last_refresh[agent.id] = self._clock()
        if len(due) <= self._spec.max_full_drafts:
            # Everyone gets a draft anyway, so score and draft at the same time.
            urges, texts = await asyncio.gather(
                self._score_urges(transcript, due),
                asyncio.gather(*(self._draft(a, transcript) for a in due)),
            )
            top = due
        else:
            urges = await self._score_urges(transcript, due)
            top = sorted(due, key=lambda a: (-urges[a.id], a.id))[: self._spec.max_full_drafts]
            texts = list(await asyncio.gather(*(self._draft(a, transcript) for a in top)))
        fresh = {agent.id: text for agent, text in zip(top, texts, strict=True)}
        for agent in due:
            text = fresh.get(agent.id, self._still_current_text(agent.id, transcript))
            self._drafts[agent.id] = Draft(agent.id, urges[agent.id], text, len(transcript))
        return self.drafts

    def _due_agents(self, speaking_id: str | None, force: bool) -> list[AgentConfig]:
        now = self._clock()
        return [
            a
            for a in self._session.agents
            if a.id != speaking_id
            and (
                force
                or now - self._last_refresh.get(a.id, float("-inf")) >= self._spec.min_interval_s
            )
        ]

    def _still_current_text(self, agent_id: str, transcript: Transcript) -> str:
        draft = self._drafts.get(agent_id)
        return draft.text if draft and draft.transcript_len == len(transcript) else ""

    async def _score_urges(
        self, transcript: Transcript, agents: list[AgentConfig]
    ) -> dict[str, float]:
        urges = {a.id: self._previous_urge(a.id) for a in agents}
        prompt = render(
            PROMPTS / "urge.md",
            topic=self._session.topic.title,
            transcript=self._recent(transcript),
            candidates="\n".join(f"- {describe(a, self._catalog)}" for a in agents),
        )
        try:
            reply = await self._llm.complete(
                [ChatMessage(role="user", content=prompt)],
                model=self._spec.fast_model,
                max_tokens=self._spec.urge_max_tokens,
                json_schema=("urges", _URGE_SCHEMA),
            )
            rated = json.loads(reply)["agents"]
        except (ProviderError, ValueError, KeyError, TypeError) as exc:
            log.warning("Urge scoring failed, using previous urges: %s", exc)
            return urges
        for item in rated:
            agent_id = _match_id(item.get("id") if isinstance(item, dict) else None, urges)
            if agent_id:
                urges[agent_id] = _clamp(item.get("urge"))
        return urges

    def _previous_urge(self, agent_id: str) -> float:
        draft = self._drafts.get(agent_id)
        return draft.urge if draft else NEUTRAL_URGE

    async def _draft(self, agent: AgentConfig, transcript: Transcript) -> str:
        preset = self._catalog.presets[agent.preset]
        prompt = render(
            PROMPTS / "draft.md",
            transcript=self._recent(transcript),
            length=preset.draft_instruction,
        )
        try:
            reply = await self._llm.complete(
                [
                    ChatMessage(
                        role="system",
                        content=build_persona(agent, self._session, self._catalog),
                    ),
                    ChatMessage(role="user", content=prompt),
                ],
                model=self._spec.fast_model,
                max_tokens=preset.draft_max_tokens,
            )
        except ProviderError as exc:
            log.warning("Draft failed for %s: %s", agent.id, exc)
            return ""
        return clean_spoken(reply, agent.name)

    def _recent(self, transcript: Transcript) -> str:
        return format_for_prompt(
            transcript.recent(self._spec.recent_utterances), self._session.names()
        )


def _match_id(raw: object, known: Mapping[str, float]) -> str | None:
    """Models sometimes echo extra text ("agent-1 (Dev)"); match on the leading id."""
    if not isinstance(raw, str):
        return None
    token = raw.strip().split(" ")[0].strip("()[],:")
    return token if token in known else None


def _clamp(value: object) -> float:
    try:
        return min(1.0, max(0.0, float(value)))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return NEUTRAL_URGE
