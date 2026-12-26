"""Builds an agent's system prompt from its configuration."""

from pathlib import Path

from config.catalog import Catalog
from config.session import AgentConfig, SessionConfig, Stance
from shared.prompts import render

PROMPTS = Path(__file__).parent / "prompts"

_STANCE_LINES: dict[Stance, str] = {
    "for": "You argue FOR this statement.",
    "against": "You argue AGAINST this statement.",
    "independent": "You hold your own independent view and bring an angle others have not.",
}


def build_persona(agent: AgentConfig, session: SessionConfig, catalog: Catalog) -> str:
    preset = catalog.presets[agent.preset]
    others = [name for pid, name in session.names().items() if pid not in (agent.id, "moderator")]
    return render(
        PROMPTS / "persona.md",
        name=agent.name,
        topic=session.topic.title,
        stance=_STANCE_LINES[agent.stance],
        others=", ".join(others),
        knowledge=preset.knowledge,
        reasoning=preset.reasoning,
        argument_quality=preset.argument_quality,
        personality=catalog.personalities[agent.personality].instruction,
        aggression=aggression_line(agent.aggression),
    )


def aggression_line(aggression: float) -> str:
    if aggression < 0.34:
        return "You rarely challenge others; you prefer to agree where you can."
    if aggression < 0.67:
        return "You challenge others when you strongly disagree."
    return "You often challenge others head-on and press them on weak points."


def describe(agent: AgentConfig, catalog: Catalog) -> str:
    """One-line summary used when an observer rates who wants to speak."""
    personality = catalog.personalities[agent.personality].label.lower()
    preset = catalog.presets[agent.preset].label.lower()
    return f'id "{agent.id}": {agent.name}, stance {agent.stance}, {personality}, {preset}'
