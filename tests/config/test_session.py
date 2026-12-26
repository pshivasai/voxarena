import pytest
from pydantic import ValidationError

from config.catalog import load_catalog
from config.session import AgentRequest, SessionRequest, build_session
from shared.topic import Topic

BINARY = Topic(title="AI should replace human jobs", category="technology", kind="binary")
OPEN = Topic(title="The future of work", category="business", kind="open")


def agent(stance: str = "oppose_user", **kw: object) -> AgentRequest:
    return AgentRequest(stance=stance, **kw)  # type: ignore[arg-type]


def test_builds_agents_with_ids_names_voices_and_resolved_stances() -> None:
    request = SessionRequest(
        topic=BINARY,
        duration_minutes=5,
        user_stance="for",
        agents=[agent("support_user"), agent("oppose_user", preset="advanced", aggression=0.9)],
    )
    session = build_session(request, load_catalog())

    assert [a.id for a in session.agents] == ["agent-1", "agent-2"]
    assert [a.stance for a in session.agents] == ["for", "against"]
    assert session.agents[1].preset == "advanced"
    assert session.agents[1].aggression == 0.9
    voices = [a.voice for a in session.agents] + [session.moderator_voice]
    assert len(set(voices)) == len(voices)
    assert all(a.name for a in session.agents)
    assert session.mode == "group_discussion"
    assert session.style == "diplomatic"


def test_independent_agents_on_binary_topic_get_a_mix_including_opposition() -> None:
    request = SessionRequest(
        topic=BINARY,
        duration_minutes=10,
        user_stance="against",
        agents=[agent("independent"), agent("independent"), agent("independent")],
    )
    stances = [a.stance for a in build_session(request, load_catalog()).agents]
    assert "for" in stances  # at least one opposes the user
    assert set(stances) <= {"for", "against"}


def test_binary_topic_where_everyone_agrees_with_user_is_rejected() -> None:
    request = SessionRequest(
        topic=BINARY, duration_minutes=5, user_stance="for", agents=[agent("support_user")]
    )
    with pytest.raises(ValueError, match="oppose"):
        build_session(request, load_catalog())


def test_open_topic_makes_everyone_independent() -> None:
    request = SessionRequest(
        topic=OPEN,
        duration_minutes=5,
        user_stance="independent",
        agents=[agent("support_user"), agent("oppose_user")],
    )
    session = build_session(request, load_catalog())
    assert session.user_stance == "independent"
    assert {a.stance for a in session.agents} == {"independent"}


def test_binary_topic_requires_user_to_pick_a_side() -> None:
    request = SessionRequest(
        topic=BINARY, duration_minutes=5, user_stance="independent", agents=[agent()]
    )
    with pytest.raises(ValueError, match="for or against"):
        build_session(request, load_catalog())


@pytest.mark.parametrize("count", [0, 4])
def test_agent_count_must_be_one_to_three(count: int) -> None:
    with pytest.raises(ValidationError):
        SessionRequest(
            topic=BINARY, duration_minutes=5, user_stance="for", agents=[agent()] * count
        )


def test_duration_must_be_5_or_10() -> None:
    with pytest.raises(ValidationError):
        SessionRequest(topic=BINARY, duration_minutes=7, user_stance="for", agents=[agent()])  # type: ignore[arg-type]


def test_aggression_must_be_between_0_and_1() -> None:
    with pytest.raises(ValidationError):
        agent(aggression=1.5)
