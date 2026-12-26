"""Expands a winning draft into the rest of the agent's turn, phrase by phrase."""

import logging
from collections.abc import AsyncIterator
from pathlib import Path

from agents.persona import build_persona
from config.catalog import Catalog
from config.session import SessionConfig
from shared.errors import ProviderError
from shared.llm import ChatMessage, LLMClient
from shared.prompts import render
from shared.transcript import Transcript, format_for_prompt
from voice.phrases import PhraseSplitter

log = logging.getLogger(__name__)
PROMPTS = Path(__file__).parent / "prompts"


class Speaker:
    def __init__(self, llm: LLMClient, session: SessionConfig, catalog: Catalog) -> None:
        self._llm = llm
        self._session = session
        self._catalog = catalog

    async def expand(self, agent_id: str, said: str, transcript: Transcript) -> AsyncIterator[str]:
        """Yield phrases that continue the turn. Ends quietly if the LLM fails."""
        agent = self._session.agent(agent_id)
        prompt = render(
            PROMPTS / "expand.md",
            transcript=format_for_prompt(
                transcript.recent(self._catalog.drafting.recent_utterances),
                self._session.names(),
            ),
            said=said,
            more=self._catalog.presets[agent.preset].continue_instruction,
        )
        messages = [
            ChatMessage(role="system", content=build_persona(agent, self._session, self._catalog)),
            ChatMessage(role="user", content=prompt),
        ]
        splitter = PhraseSplitter()
        try:
            async for chunk in self._llm.stream(
                messages,
                model=self._catalog.drafting.fast_model,
                max_tokens=self._catalog.presets[agent.preset].turn_max_tokens,
            ):
                for phrase in splitter.feed(chunk):
                    yield phrase
        except ProviderError as exc:
            log.warning("Expansion failed for %s, ending turn: %s", agent_id, exc)
            return
        for phrase in splitter.flush():
            yield phrase
