"""The moderator: decides when to step in (rules) and what to say (templates, or the LLM)."""

import logging
from functools import cache
from pathlib import Path
from string import Template
from typing import Literal

import yaml
from pydantic import BaseModel

from config.catalog import Catalog
from config.session import SessionConfig
from shared.errors import ProviderError
from shared.llm import ChatMessage, LLMClient
from shared.participants import HUMAN_ID
from shared.prompts import render
from shared.transcript import Transcript, format_for_prompt

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"

ActionKind = Literal["open", "invite", "redirect", "new_angle", "time_warning", "close"]


class ModeratorAction(BaseModel):
    kind: ActionKind
    target_id: str | None = None
    """Who the moderator hands the floor to, if anyone."""


@cache
def _lines() -> dict[str, str]:
    lines: dict[str, str] = yaml.safe_load((PROMPTS / "moderator_lines.yaml").read_text())
    return lines


class Moderator:
    def __init__(self, llm: LLMClient, session: SessionConfig, catalog: Catalog) -> None:
        self._llm = llm
        self._session = session
        self._spec = catalog.moderation
        self._style = catalog.styles[session.style]
        self._recent = catalog.drafting.recent_utterances

    def step_in_action(self, transcript: Transcript, now_s: float) -> ModeratorAction:
        """The floor has gone dead: invite whoever has been quiet longest, or add a new angle."""
        quietest = self._quietest(transcript, exclude=None)
        last = transcript.last_spoke_at(quietest) or 0.0
        if now_s - last >= self._spec.quiet_after_s:
            return ModeratorAction(kind="invite", target_id=quietest)
        return ModeratorAction(kind="new_angle")

    def hog_action(self, transcript: Transcript, now_s: float) -> ModeratorAction | None:
        """Redirect if the last speaker holds too much of the recent floor."""
        last = transcript.last()
        if last is None or len(self._session.agents) + 1 < self._spec.hog_min_speakers:
            return None
        since = now_s - self._style.floor_window_s
        total = transcript.total_speaking_time(since)
        spoken = transcript.speaking_time(last.speaker_id, since)
        if spoken < self._spec.hog_min_speaking_s or spoken / total <= self._spec.hog_share:
            return None
        target = self._quietest(transcript, exclude=last.speaker_id)
        return ModeratorAction(kind="redirect", target_id=target)

    async def line(self, action: ModeratorAction, transcript: Transcript) -> str:
        if action.kind == "new_angle":
            return await self._new_angle(transcript)
        names = self._session.names()
        return Template(_lines()[action.kind]).substitute(
            user=self._session.user_name,
            topic=self._session.topic.title,
            names=_join([a.name for a in self._session.agents]),
            target=names.get(action.target_id or "", ""),
        )

    def _quietest(self, transcript: Transcript, exclude: str | None) -> str:
        ids = [HUMAN_ID, *(a.id for a in self._session.agents)]
        candidates = [pid for pid in ids if pid != exclude]
        return min(candidates, key=lambda pid: transcript.last_spoke_at(pid) or -1.0)

    async def _new_angle(self, transcript: Transcript) -> str:
        prompt = render(
            PROMPTS / "new_angle.md",
            topic=self._session.topic.title,
            transcript=format_for_prompt(transcript.recent(self._recent), self._session.names()),
        )
        try:
            reply = await self._llm.complete(
                [ChatMessage(role="user", content=prompt)], model=self._spec.model, max_tokens=120
            )
        except ProviderError as exc:
            log.warning("Moderator new angle failed, using fallback: %s", exc)
            return _lines()["new_angle_fallback"]
        return reply.strip().strip('"') or _lines()["new_angle_fallback"]


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
