from config.catalog import load_catalog
from config.session import SessionConfig
from orchestrator.moderator import Moderator, ModeratorAction
from shared.errors import ProviderError
from shared.participants import HUMAN_ID
from shared.transcript import Transcript, Utterance
from tests.fakes.llm import FakeLLM


def transcript(*turns: tuple[str, float, float]) -> Transcript:
    t = Transcript()
    for speaker, start, end in turns:
        t.add(Utterance(speaker_id=speaker, text="point", start_s=start, end_s=end))
    return t


def moderator(session: SessionConfig, llm: FakeLLM | None = None) -> Moderator:
    return Moderator(llm or FakeLLM(), session, load_catalog())


def test_step_in_invites_the_human_when_they_are_quietest(session: SessionConfig) -> None:
    t = transcript(("agent-1", 0, 20), ("agent-2", 20, 30), ("agent-3", 30, 40))
    action = moderator(session).step_in_action(t, now_s=60)
    assert action == ModeratorAction(kind="invite", target_id=HUMAN_ID)


def test_step_in_invites_a_quiet_agent(session: SessionConfig) -> None:
    t = transcript(("user", 0, 5), ("agent-1", 5, 10), ("user", 50, 60), ("agent-3", 60, 70))
    action = moderator(session).step_in_action(t, now_s=80)
    assert action == ModeratorAction(kind="invite", target_id="agent-2")


def test_step_in_adds_a_new_angle_when_everyone_spoke_recently(session: SessionConfig) -> None:
    t = transcript(("user", 30, 35), ("agent-1", 35, 40), ("agent-2", 40, 45), ("agent-3", 45, 50))
    assert moderator(session).step_in_action(t, now_s=56).kind == "new_angle"


def test_hog_is_redirected_to_the_quietest_other_participant(session: SessionConfig) -> None:
    t = transcript(("user", 10, 15), ("agent-3", 18, 22), ("agent-1", 22, 80))
    action = moderator(session).hog_action(t, now_s=81)
    assert action == ModeratorAction(kind="redirect", target_id="agent-2")


def test_no_redirect_when_floor_is_shared(session: SessionConfig) -> None:
    t = transcript(("user", 0, 20), ("agent-1", 20, 40), ("agent-2", 40, 60), ("agent-3", 60, 80))
    assert moderator(session).hog_action(t, now_s=81) is None


def test_no_redirect_for_short_bursts(session: SessionConfig) -> None:
    t = transcript(("user", 0, 2), ("agent-1", 2, 6))
    assert moderator(session).hog_action(t, now_s=7) is None


def test_no_redirect_with_too_few_speakers(session: SessionConfig) -> None:
    small = session.model_copy(update={"agents": session.agents[:1]})
    t = transcript(("user", 0, 5), ("agent-1", 5, 80))
    assert moderator(small).hog_action(t, now_s=81) is None


async def test_template_lines_name_the_right_people(session: SessionConfig) -> None:
    m = moderator(session)
    opening = await m.line(ModeratorAction(kind="open", target_id=HUMAN_ID), Transcript())
    assert session.topic.title in opening
    assert "Priya" in opening
    assert all(a.name in opening for a in session.agents)
    invite = await m.line(ModeratorAction(kind="invite", target_id="agent-2"), Transcript())
    assert invite.startswith(session.agents[1].name)


async def test_new_angle_uses_the_llm(session: SessionConfig) -> None:
    llm = FakeLLM(replies=["What about small towns?"])
    line = await moderator(session, llm).line(ModeratorAction(kind="new_angle"), Transcript())
    assert line == "What about small towns?"
    assert session.topic.title in llm.calls[0].prompt


async def test_new_angle_falls_back_when_llm_fails(session: SessionConfig) -> None:
    llm = FakeLLM(replies=[ProviderError("down")])
    line = await moderator(session, llm).line(ModeratorAction(kind="new_angle"), Transcript())
    assert line.startswith("Let's look at this from a different angle")
