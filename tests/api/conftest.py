import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.services import Services
from tests.fakes.llm import FakeLLM, LLMCall
from tests.fakes.voice import FakeSTT, FakeTTS

KEYS = [
    "clarity",
    "relevance",
    "reasoning",
    "leadership",
    "listening",
    "participation",
    "confidence",
]

EVALUATION = {
    "summary": "You argued clearly.",
    "strengths": ["Clear opener"],
    "improvements": ["Use data"],
    "metrics": [
        {"key": k, "score": 6, "explanation": "ok", "evidence": [], "suggestion": "more"}
        for k in KEYS
    ],
    "agents": [],
    "ranking": [{"id": "user", "score": 6, "reason": "solid"}],
}


def _llm_reply(call: LLMCall) -> str:
    if "group discussion panel" in call.prompt:  # the report's evaluation prompt
        return json.dumps(EVALUATION)
    if call.json_schema is not None and call.json_schema[0] == "topic":
        return json.dumps({"title": "How should India prepare its workforce for AI?"})
    if call.json_schema is not None:
        return json.dumps({"agents": []})
    return "" if call.streamed else "A fair point."


@pytest.fixture
def services() -> Services:
    return Services(llm=FakeLLM(handler=_llm_reply), stt=FakeSTT(), tts=FakeTTS())


@pytest.fixture
def client(services: Services, tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(services=services, data_dir=tmp_path)
    with TestClient(app) as test_client:
        yield test_client


SESSION_BODY = {
    "topic": {
        "title": "AI will create more jobs than it destroys",
        "category": "technology",
        "kind": "binary",
    },
    "duration_minutes": 5,
    "user_stance": "for",
    "user_name": "Priya",
    "agents": [
        {
            "preset": "advanced",
            "aggression": 0.8,
            "personality": "aggressive",
            "stance": "oppose_user",
        }
    ],
}
