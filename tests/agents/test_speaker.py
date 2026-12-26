from agents.speaker import Speaker
from config.catalog import load_catalog
from config.session import SessionConfig
from shared.errors import ProviderError
from shared.transcript import Transcript
from tests.fakes.llm import FakeLLM


async def collect(speaker: Speaker, agent_id: str, said: str) -> list[str]:
    return [p async for p in speaker.expand(agent_id, said, Transcript())]


async def test_expand_streams_phrases_and_uses_the_turn_budget(session: SessionConfig) -> None:
    llm = FakeLLM(replies=["Automation hits routine work first. Retraining lags behind."])

    phrases = await collect(Speaker(llm, session, load_catalog()), "agent-1", "I disagree.")

    assert phrases == ["Automation hits routine work first.", "Retraining lags behind."]
    call = llm.calls[0]
    assert call.streamed
    assert call.max_tokens == load_catalog().presets["advanced"].turn_max_tokens
    assert "I disagree." in call.prompt
    assert load_catalog().presets["advanced"].continue_instruction in call.prompt
    assert "Do not address anyone by name again" in call.prompt


async def test_provider_error_ends_the_turn_quietly(session: SessionConfig) -> None:
    llm = FakeLLM(replies=[ProviderError("down")])
    assert await collect(Speaker(llm, session, load_catalog()), "agent-1", "Hi.") == []


async def test_empty_continuation_yields_nothing(session: SessionConfig) -> None:
    llm = FakeLLM(replies=[""])
    assert await collect(Speaker(llm, session, load_catalog()), "agent-2", "Okay.") == []
