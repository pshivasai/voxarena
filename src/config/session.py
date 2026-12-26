"""Session configuration: what the user picks, and the resolved config the session runs on."""

from typing import Literal

from pydantic import BaseModel, Field

from config.catalog import Catalog, PersonalityName, PresetName, StyleName
from shared.participants import HUMAN_ID, MODERATOR_ID
from shared.topic import Topic

Stance = Literal["for", "against", "independent"]
StanceChoice = Literal["support_user", "oppose_user", "independent"]
Mode = Literal["group_discussion"]


class AgentRequest(BaseModel):
    """One AI participant as the user configures it."""

    preset: PresetName = "intermediate"
    aggression: float = Field(default=0.5, ge=0, le=1)
    personality: PersonalityName = "neutral"
    stance: StanceChoice = "independent"


class SessionRequest(BaseModel):
    """Everything the user picks before entering the arena."""

    topic: Topic
    duration_minutes: Literal[5, 10]
    user_stance: Stance
    agents: list[AgentRequest] = Field(min_length=1, max_length=3)
    style: StyleName = "diplomatic"
    user_name: str = Field(default="Guest", min_length=1, max_length=40)


class AgentConfig(BaseModel):
    id: str
    name: str
    voice: str
    preset: PresetName
    aggression: float
    personality: PersonalityName
    stance: Stance


class SessionConfig(BaseModel):
    topic: Topic
    duration_minutes: int
    mode: Mode
    style: StyleName
    user_stance: Stance
    user_name: str
    agents: list[AgentConfig]
    moderator_voice: str

    def names(self) -> dict[str, str]:
        """Display name for every participant id."""
        return {
            HUMAN_ID: self.user_name,
            MODERATOR_ID: "Moderator",
            **{a.id: a.name for a in self.agents},
        }

    def agent(self, agent_id: str) -> AgentConfig:
        for agent in self.agents:
            if agent.id == agent_id:
                return agent
        raise KeyError(agent_id)


def build_session(request: SessionRequest, catalog: Catalog) -> SessionConfig:
    """Resolve stances, names and voices. Raises ValueError for an invalid setup."""
    user_stance = _resolve_user_stance(request)
    stances = _resolve_agent_stances(request, user_stance)
    agents = [
        AgentConfig(
            id=f"agent-{i + 1}",
            name=voice.name,
            voice=voice.voice,
            preset=choice.preset,
            aggression=choice.aggression,
            personality=choice.personality,
            stance=stance,
        )
        for i, (choice, stance, voice) in enumerate(
            zip(request.agents, stances, catalog.voices.agents, strict=False)
        )
    ]
    return SessionConfig(
        topic=request.topic,
        duration_minutes=request.duration_minutes,
        mode="group_discussion",
        style=request.style,
        user_stance=user_stance,
        user_name=request.user_name.strip() or "Guest",
        agents=agents,
        moderator_voice=catalog.voices.moderator.voice,
    )


def _resolve_user_stance(request: SessionRequest) -> Stance:
    if request.topic.kind == "open":
        return "independent"
    if request.user_stance == "independent":
        raise ValueError("For a debate-style topic, pick for or against.")
    return request.user_stance


def _resolve_agent_stances(request: SessionRequest, user_stance: Stance) -> list[Stance]:
    if user_stance == "independent":
        return ["independent"] * len(request.agents)
    opposite: Stance = "against" if user_stance == "for" else "for"
    stances: list[Stance] = []
    next_independent = opposite
    for choice in request.agents:
        if choice.stance == "support_user":
            stances.append(user_stance)
        elif choice.stance == "oppose_user":
            stances.append(opposite)
        else:
            stances.append(next_independent)
            next_independent = user_stance if next_independent == opposite else opposite
    if opposite not in stances:
        raise ValueError("At least one AI participant must oppose your position.")
    return stances
