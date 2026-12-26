import json

from agents.drafter import Drafter
from config.catalog import load_catalog
from config.session import SessionConfig
from shared.errors import ProviderError
from shared.transcript import Transcript, Utterance
from tests.fakes.llm import FakeLLM, LLMCall


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def transcript_with(text: str) -> Transcript:
    t = Transcript()
    t.add(Utterance(speaker_id="user", text=text, start_s=0, end_s=3))
    return t


def urges(**values: float) -> str:
    return json.dumps(
        {"agents": [{"id": k.replace("_", "-"), "urge": v} for k, v in values.items()]}
    )


def make_handler(
    session: SessionConfig,
    urge_reply: str | Exception,
    drafts: dict[str, str | Exception] | None = None,
):
    drafts = drafts or {}
    names = {a.id: a.name for a in session.agents}

    def handler(call: LLMCall) -> str | Exception:
        if call.json_schema is not None:
            return urge_reply
        for agent_id, reply in drafts.items():
            if f"You are {names[agent_id]}," in call.system:
                return reply
        return "Default draft."

    return handler


def drafter(
    llm: FakeLLM, session: SessionConfig, clock: Clock | None = None, max_full_drafts: int = 2
) -> Drafter:
    catalog = load_catalog()
    drafting = catalog.drafting.model_copy(update={"max_full_drafts": max_full_drafts})
    return Drafter(
        llm, session, catalog.model_copy(update={"drafting": drafting}), clock=clock or Clock()
    )


async def test_scores_everyone_then_drafts_only_the_top_candidates(session: SessionConfig) -> None:
    llm = FakeLLM(
        handler=make_handler(
            session,
            urges(agent_1=0.9, agent_2=0.2, agent_3=0.6),
            {"agent-1": "That's simply not true.", "agent-3": "Let me add a nuance."},
        )
    )

    drafts = await drafter(llm, session).refresh(transcript_with("AI is great for jobs."))

    assert drafts["agent-1"].urge == 0.9 and drafts["agent-1"].text == "That's simply not true."
    assert drafts["agent-3"].text == "Let me add a nuance."
    assert drafts["agent-2"].urge == 0.2 and drafts["agent-2"].text == ""
    assert len(llm.calls) == 3  # one batched urge call + two drafts
    assert all(c.model == "sarvam-105b-conversations" for c in llm.calls)
    assert "AI is great for jobs." in llm.calls[1].prompt


async def test_agent_currently_speaking_is_skipped(session: SessionConfig) -> None:
    llm = FakeLLM(handler=make_handler(session, urges(agent_2=0.5, agent_3=0.4)))

    drafts = await drafter(llm, session).refresh(transcript_with("x"), speaking_id="agent-1")

    assert "agent-1" not in drafts
    assert "agent-1" not in llm.calls[0].prompt


async def test_refresh_is_throttled_per_agent(session: SessionConfig) -> None:
    clock = Clock()
    llm = FakeLLM(handler=make_handler(session, urges(agent_1=0.5, agent_2=0.5, agent_3=0.5)))
    d = drafter(llm, session, clock)

    await d.refresh(transcript_with("a"))
    calls_after_first = len(llm.calls)
    clock.now += 1
    await d.refresh(transcript_with("b"))
    assert len(llm.calls) == calls_after_first

    clock.now += load_catalog().drafting.min_interval_s
    await d.refresh(transcript_with("c"))
    assert len(llm.calls) > calls_after_first


async def test_failed_urge_call_falls_back_to_neutral_urge(session: SessionConfig) -> None:
    llm = FakeLLM(handler=make_handler(session, ProviderError("down")))

    drafts = await drafter(llm, session).refresh(transcript_with("x"))

    assert {d.urge for d in drafts.values()} == {0.5}
    assert sum(1 for d in drafts.values() if d.text) == 2


async def test_bad_urge_json_is_ignored_and_values_clamped(session: SessionConfig) -> None:
    reply = json.dumps({"agents": [{"id": "agent-1", "urge": 7}, {"id": "next", "urge": 0.9}]})
    llm = FakeLLM(handler=make_handler(session, reply))

    drafts = await drafter(llm, session).refresh(transcript_with("x"))

    assert drafts["agent-1"].urge == 1.0
    assert "next" not in drafts
    assert drafts["agent-2"].urge == 0.5


async def test_one_failed_draft_does_not_affect_others(session: SessionConfig) -> None:
    llm = FakeLLM(
        handler=make_handler(
            session,
            urges(agent_1=0.9, agent_2=0.1, agent_3=0.8),
            {"agent-1": ProviderError("timeout"), "agent-3": "Fair point, but costs matter."},
        )
    )

    drafts = await drafter(llm, session).refresh(transcript_with("x"))

    assert drafts["agent-1"].text == ""
    assert drafts["agent-3"].text == "Fair point, but costs matter."


async def test_draft_text_is_cleaned(session: SessionConfig) -> None:
    name = session.agents[0].name
    llm = FakeLLM(
        handler=make_handler(session, urges(agent_1=0.9), {"agent-1": f'"{name}: I disagree."'})
    )

    drafts = await drafter(llm, session).refresh(transcript_with("x"))

    assert drafts["agent-1"].text == "I disagree."


async def test_take_removes_the_winning_draft(session: SessionConfig) -> None:
    llm = FakeLLM(handler=make_handler(session, urges(agent_1=0.9)))
    d = drafter(llm, session)
    await d.refresh(transcript_with("x"))

    taken = d.take("agent-1")

    assert taken is not None and taken.text
    assert "agent-1" not in d.drafts
    assert d.take("agent-1") is None


async def test_urge_ids_with_names_attached_are_still_matched(session: SessionConfig) -> None:
    reply = json.dumps(
        {"agents": [{"id": "agent-1 (Dev)", "urge": 0.95}, {"id": "agent-3", "urge": 0.2}]}
    )
    llm = FakeLLM(handler=make_handler(session, reply))

    drafts = await drafter(llm, session).refresh(transcript_with("x"))

    assert drafts["agent-1"].urge == 0.95
    assert drafts["agent-3"].urge == 0.2


async def test_draft_prompt_includes_the_presets_length_limit(session: SessionConfig) -> None:
    llm = FakeLLM(handler=make_handler(session, urges(agent_1=0.9, agent_2=0.8)))

    await drafter(llm, session).refresh(transcript_with("x"))

    beginner = load_catalog().presets["beginner"].draft_instruction
    advanced = load_catalog().presets["advanced"].draft_instruction
    prompts = [c.prompt for c in llm.calls if c.json_schema is None]
    assert any(advanced in p for p in prompts)
    assert any(beginner in p for p in prompts)


async def test_draft_now_writes_a_draft_on_demand(session: SessionConfig) -> None:
    llm = FakeLLM(handler=make_handler(session, urges(), {"agent-2": "I agree with Priya."}))

    draft = await drafter(llm, session).draft_now("agent-2", transcript_with("x"))

    assert draft.text == "I agree with Priya."
    assert len(llm.calls) == 1  # no urge scoring


async def test_force_refresh_ignores_the_throttle(session: SessionConfig) -> None:
    clock = Clock()
    llm = FakeLLM(handler=make_handler(session, urges(agent_1=0.5, agent_2=0.5, agent_3=0.5)))
    d = drafter(llm, session, clock)
    await d.refresh(transcript_with("a"))
    calls = len(llm.calls)
    clock.now += 0.5
    await d.refresh(transcript_with("b"), force=True)
    assert len(llm.calls) > calls


async def test_drafts_everyone_alongside_urge_scoring_when_budget_allows(
    session: SessionConfig,
) -> None:
    llm = FakeLLM(
        handler=make_handler(
            session,
            urges(agent_1=0.9, agent_2=0.2, agent_3=0.6),
            {"agent-2": "I think so too."},
        )
    )

    drafts = await drafter(llm, session, max_full_drafts=3).refresh(transcript_with("x"))

    assert drafts["agent-2"].text == "I think so too."
    assert drafts["agent-2"].urge == 0.2
    assert all(d.text for d in drafts.values())
    assert len(llm.calls) == 4
