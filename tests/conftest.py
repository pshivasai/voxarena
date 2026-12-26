import pytest

from config.catalog import load_catalog
from config.session import AgentRequest, SessionConfig, SessionRequest, build_session
from shared.topic import Topic


@pytest.fixture
def session() -> SessionConfig:
    request = SessionRequest(
        topic=Topic(
            title="AI will create more jobs than it destroys", category="technology", kind="binary"
        ),
        duration_minutes=5,
        user_stance="for",
        user_name="Priya",
        agents=[
            AgentRequest(
                preset="advanced", aggression=0.9, personality="aggressive", stance="oppose_user"
            ),
            AgentRequest(
                preset="beginner", aggression=0.1, personality="passive", stance="support_user"
            ),
            AgentRequest(
                preset="intermediate", aggression=0.5, personality="neutral", stance="oppose_user"
            ),
        ],
    )
    return build_session(request, load_catalog())
