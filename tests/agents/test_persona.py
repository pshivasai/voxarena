from agents.persona import build_persona
from config.catalog import load_catalog
from config.session import SessionConfig


def test_persona_reflects_agent_configuration(session: SessionConfig) -> None:
    catalog = load_catalog()
    hawk = build_persona(session.agents[0], session, catalog)

    assert session.agents[0].name in hawk
    assert "AI will create more jobs than it destroys" in hawk
    assert "AGAINST" in hawk
    assert catalog.presets["advanced"].knowledge in hawk
    assert catalog.personalities["aggressive"].instruction in hawk
    assert "often challenge" in hawk
    assert "Priya" in hawk  # knows the other participants
    assert "Never invent what someone said" in hawk


def test_beginner_passive_supporter_gets_matching_persona(session: SessionConfig) -> None:
    catalog = load_catalog()
    shy = build_persona(session.agents[1], session, catalog)
    assert "FOR" in shy
    assert catalog.presets["beginner"].knowledge in shy
    assert catalog.personalities["passive"].instruction in shy
    assert "rarely challenge" in shy


def test_independent_stance_persona(session: SessionConfig) -> None:
    agent = session.agents[0].model_copy(update={"stance": "independent"})
    persona = build_persona(agent, session, load_catalog())
    assert "your own independent view" in persona
