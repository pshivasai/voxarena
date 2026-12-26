import asyncio
import json
from collections.abc import Callable

import pytest

from config.catalog import load_catalog
from config.session import SessionConfig
from orchestrator.runtime import SessionRuntime
from shared.participants import HUMAN_ID, MODERATOR_ID
from shared.protocol import (
    ClientEnd,
    ClientMic,
    ClientPlayback,
    ClientStart,
    FloorMsg,
    PhraseMsg,
    ServerMessage,
    SessionEndedMsg,
    StopSpeakerMsg,
    TimerMsg,
    UserPartialMsg,
    UtteranceMsg,
)
from tests.fakes.llm import FakeLLM, LLMCall
from tests.fakes.voice import FakeSTT, FakeTTS
from voice.stt import SttEvent

AGENT_LINE = "That ignores how fast automation is moving."


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class Browser:
    """Collects server messages and plays the part of the browser."""

    def __init__(self) -> None:
        self.messages: list[ServerMessage] = []
        self.runtime: SessionRuntime | None = None
        self._new = asyncio.Event()

    async def send(self, message: ServerMessage) -> None:
        self.messages.append(message)
        self._new.set()

    async def wait_for(self, match: Callable[[ServerMessage], bool]) -> ServerMessage:
        seen = 0
        async with asyncio.timeout(2):
            while True:
                for message in self.messages[seen:]:
                    if match(message):
                        return message
                seen = len(self.messages)
                self._new.clear()
                await self._new.wait()

    async def play_turn(self, speaker_id: str) -> UtteranceMsg:
        """Play every phrase of a turn until its utterance arrives."""
        assert self.runtime
        played: set[str] = set()
        start = len(self.messages)
        async with asyncio.timeout(2):
            while True:
                for m in list(self.messages[start:]):
                    if (
                        isinstance(m, PhraseMsg)
                        and m.speaker_id == speaker_id
                        and m.phrase_id not in played
                    ):
                        played.add(m.phrase_id)
                        await self.runtime.on_client(
                            ClientPlayback(phrase_id=m.phrase_id, state="started")
                        )
                        await self.runtime.on_client(
                            ClientPlayback(phrase_id=m.phrase_id, state="ended")
                        )
                    if (
                        isinstance(m, UtteranceMsg)
                        and m.utterance.speaker_id == speaker_id
                        and played
                    ):
                        return m
                self._new.clear()
                await self._new.wait()


def llm_handler(call: LLMCall) -> str:
    if call.json_schema is not None:
        return json.dumps(
            {
                "agents": [
                    {"id": "agent-1", "urge": 0.9},
                    {"id": "agent-2", "urge": 0.1},
                    {"id": "agent-3", "urge": 0.1},
                ]
            }
        )
    if call.streamed:
        return ""
    return AGENT_LINE


class Arena:
    def __init__(self, session: SessionConfig, tts: FakeTTS | None = None) -> None:
        self.clock = Clock()
        self.stt = FakeSTT()
        self.tts = tts or FakeTTS()
        self.browser = Browser()
        self.runtime = SessionRuntime(
            session,
            load_catalog(),
            llm=FakeLLM(handler=llm_handler),
            stt=self.stt,
            tts=self.tts,
            send=self.browser.send,
            clock=self.clock,
            tick_s=0.002,
        )
        self.browser.runtime = self.runtime
        self.task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "Arena":
        self.task = asyncio.create_task(self.runtime.run())
        await asyncio.wait_for(self.stt.opened.wait(), 1)
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self.task
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)

    async def start_and_open(self) -> None:
        await self.runtime.on_client(ClientStart())
        await self.browser.play_turn(MODERATOR_ID)

    async def human_says(self, idx: int, text: str) -> UtteranceMsg:
        self.clock.now += 1
        await self.stt.say(
            SttEvent(kind="speech_start", utterance_idx=idx),
            SttEvent(kind="partial", utterance_idx=idx, text=text),
        )
        self.clock.now += 2
        await self.stt.say(SttEvent(kind="speech_end", utterance_idx=idx))
        msg = await self.browser.wait_for(
            lambda m: (
                isinstance(m, UtteranceMsg)
                and m.utterance.speaker_id == HUMAN_ID
                and m.utterance.text == text
            )
        )
        assert isinstance(msg, UtteranceMsg)
        return msg


@pytest.fixture
async def arena(session: SessionConfig) -> Arena:
    return Arena(session)


async def test_moderator_opens_with_timer(arena: Arena, session: SessionConfig) -> None:
    async with arena:
        await arena.runtime.on_client(ClientStart())
        timer = await arena.browser.wait_for(lambda m: isinstance(m, TimerMsg))
        assert timer == TimerMsg(remaining_s=session.duration_minutes * 60)
        opening = await arena.browser.play_turn(MODERATOR_ID)
        assert session.topic.title in opening.utterance.text


async def test_human_turn_then_agent_replies(arena: Arena) -> None:
    async with arena:
        await arena.start_and_open()
        said = await arena.human_says(0, "I think AI creates jobs")
        assert isinstance(
            await arena.browser.wait_for(lambda m: isinstance(m, UserPartialMsg)), UserPartialMsg
        )

        await arena.stt.say(
            SttEvent(kind="final", utterance_idx=0, text="I think AI creates many jobs.")
        )
        fixed = await arena.browser.wait_for(
            lambda m: (
                isinstance(m, UtteranceMsg) and m.utterance.text == "I think AI creates many jobs."
            )
        )
        assert isinstance(fixed, UtteranceMsg) and fixed.index == said.index

        arena.clock.now += 1
        reply = await arena.browser.play_turn("agent-1")
        assert reply.utterance.text == AGENT_LINE
        assert not reply.utterance.interrupted
        assert [u.speaker_id for u in arena.runtime.transcript.utterances] == [
            MODERATOR_ID,
            HUMAN_ID,
            "agent-1",
        ]


async def test_human_interrupting_cuts_the_agent_after_its_current_phrase(arena: Arena) -> None:
    async with arena:
        await arena.start_and_open()
        await arena.human_says(0, "AI creates jobs")
        arena.clock.now += 1
        phrase = await arena.browser.wait_for(
            lambda m: isinstance(m, PhraseMsg) and m.speaker_id == "agent-1"
        )
        assert isinstance(phrase, PhraseMsg)
        await arena.runtime.on_client(ClientPlayback(phrase_id=phrase.phrase_id, state="started"))

        await arena.stt.say(
            SttEvent(kind="speech_start", utterance_idx=1),
            SttEvent(kind="partial", utterance_idx=1, text="no wait that is wrong"),
        )
        stop = await arena.browser.wait_for(lambda m: isinstance(m, StopSpeakerMsg))
        assert stop == StopSpeakerMsg(speaker_id="agent-1", after_phrase_id=phrase.phrase_id)

        await arena.runtime.on_client(ClientPlayback(phrase_id=phrase.phrase_id, state="ended"))
        cut = await arena.browser.wait_for(
            lambda m: isinstance(m, UtteranceMsg) and m.utterance.speaker_id == "agent-1"
        )
        assert isinstance(cut, UtteranceMsg) and cut.utterance.interrupted
        floor = await arena.browser.wait_for(
            lambda m: isinstance(m, FloorMsg) and m.speaker_id == HUMAN_ID and m is not None
        )
        assert floor


async def test_user_can_end_the_session(arena: Arena) -> None:
    async with arena:
        await arena.start_and_open()
        await arena.runtime.on_client(ClientEnd())
        ended = await arena.browser.wait_for(lambda m: isinstance(m, SessionEndedMsg))
        assert ended == SessionEndedMsg(reason="user_ended")
        assert arena.task
        await asyncio.wait_for(arena.task, 1)


async def test_time_up_closes_and_ends(arena: Arena, session: SessionConfig) -> None:
    async with arena:
        await arena.start_and_open()
        arena.clock.now += session.duration_minutes * 60 + 1
        closing = await arena.browser.play_turn(MODERATOR_ID)
        assert "That's time" in closing.utterance.text
        ended = await arena.browser.wait_for(lambda m: isinstance(m, SessionEndedMsg))
        assert ended == SessionEndedMsg(reason="time_up")


async def test_mic_toggle_gates_audio_and_flushes_silence(arena: Arena) -> None:
    async with arena:
        await arena.runtime.on_client(ClientStart())
        await arena.runtime.on_client(ClientMic(on=True))
        await arena.runtime.on_audio(b"\x01\x02" * 800)
        assert arena.stt.stream.audio == [b"\x01\x02" * 800]

        await arena.runtime.on_client(ClientMic(on=False))
        silence = [a for a in arena.stt.stream.audio[1:]]
        assert silence and all(set(a) == {0} for a in silence)

        count = len(arena.stt.stream.audio)
        await arena.runtime.on_audio(b"\x05" * 100)
        assert len(arena.stt.stream.audio) == count  # ignored while the mic is off


async def test_tts_failure_keeps_the_session_going(session: SessionConfig) -> None:
    async with Arena(session, tts=FakeTTS(fail_on="Welcome")) as arena:
        await arena.runtime.on_client(ClientStart())
        opening = await arena.browser.play_turn(MODERATOR_ID)
        assert "Welcome" in opening.utterance.text
