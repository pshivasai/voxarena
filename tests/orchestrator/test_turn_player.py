import asyncio
from collections.abc import AsyncIterator

from orchestrator.turn_player import TurnPlayer
from shared.protocol import NoticeMsg, PhraseMsg, ServerMessage, StopSpeakerMsg
from tests.fakes.voice import FakeTTS
from voice.tts import AudioClip


class Client:
    def __init__(self) -> None:
        self.messages: list[ServerMessage] = []
        self.new = asyncio.Event()

    async def send(self, message: ServerMessage) -> None:
        self.messages.append(message)
        self.new.set()

    def phrases(self) -> list[PhraseMsg]:
        return [m for m in self.messages if isinstance(m, PhraseMsg)]

    async def wait_phrases(self, count: int) -> list[PhraseMsg]:
        while len(self.phrases()) < count:
            self.new.clear()
            await asyncio.wait_for(self.new.wait(), 1)
        return self.phrases()


async def phrases(*texts: str) -> AsyncIterator[str]:
    for text in texts:
        yield text


def player(client: Client, tts: FakeTTS | None = None, **kw: object) -> TurnPlayer:
    clock = iter(float(i) for i in range(1000))
    return TurnPlayer(
        "agent-1",
        "dev_voice",
        tts or FakeTTS(),
        client.send,
        clock=lambda: next(clock),
        **kw,  # type: ignore[arg-type]
    )


async def test_plays_all_phrases_and_finishes_when_playback_ends() -> None:
    client = Client()
    p = player(client)
    task = asyncio.create_task(p.play(phrases("One.", "Two.")))
    sent = await client.wait_phrases(2)
    assert [m.text for m in sent] == ["One.", "Two."]
    assert sent[0].audio_b64 and sent[0].mime == "audio/wav"
    for m in sent:
        p.on_playback(m.phrase_id, "started")
        p.on_playback(m.phrase_id, "ended")
    played = await asyncio.wait_for(task, 1)
    assert played.text == "One. Two."
    assert not played.interrupted


async def test_stop_finishes_current_phrase_and_drops_the_rest() -> None:
    client = Client()
    p = player(client)
    task = asyncio.create_task(p.play(phrases("One.", "Two.", "Three.")))
    sent = await client.wait_phrases(3)
    p.on_playback(sent[0].phrase_id, "started")

    await p.stop()

    stop = [m for m in client.messages if isinstance(m, StopSpeakerMsg)]
    assert stop == [StopSpeakerMsg(speaker_id="agent-1", after_phrase_id=sent[0].phrase_id)]
    assert not task.done()
    p.on_playback(sent[0].phrase_id, "ended")
    played = await asyncio.wait_for(task, 1)
    assert played.text == "One."
    assert played.interrupted


async def test_stop_before_anything_plays_ends_immediately() -> None:
    client = Client()
    p = player(client)
    task = asyncio.create_task(p.play(phrases("One.")))
    await client.wait_phrases(1)
    await p.stop()
    played = await asyncio.wait_for(task, 1)
    assert played.text == ""
    assert played.interrupted


async def test_tts_failure_sends_text_only_and_a_notice() -> None:
    client = Client()
    p = player(client, FakeTTS(fail_on="Two"))
    task = asyncio.create_task(p.play(phrases("One.", "Two.")))
    sent = await client.wait_phrases(2)
    assert sent[1].audio_b64 is None
    assert any(isinstance(m, NoticeMsg) for m in client.messages)
    for m in sent:
        p.on_playback(m.phrase_id, "started")
        p.on_playback(m.phrase_id, "ended")
    assert (await asyncio.wait_for(task, 1)).text == "One. Two."


async def test_presynthesized_first_phrase_skips_tts() -> None:
    client = Client()
    tts = FakeTTS()
    ready = AudioClip(audio=b"ready", mime_type="audio/wav")
    p = player(client, tts, ready={"One.": ready})
    task = asyncio.create_task(p.play(phrases("One.", "Two.")))
    sent = await client.wait_phrases(2)
    assert tts.calls == [("Two.", "dev_voice")]
    for m in sent:
        p.on_playback(m.phrase_id, "ended")
    await asyncio.wait_for(task, 1)


async def test_missing_playback_reports_time_out() -> None:
    client = Client()
    p = player(client, playback_timeout_s=0.05)
    played = await asyncio.wait_for(p.play(phrases("One.")), 1)
    assert played.text == "One."
