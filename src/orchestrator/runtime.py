"""Session runtime: runs one live discussion.

Wires speech-to-text, the floor manager, the agents, the moderator and text-to-speech
together, and talks to the browser through `send` and `on_client` / `on_audio`.
"""

import asyncio
import logging
import math
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Any

from agents.drafter import Drafter
from agents.speaker import Speaker
from config.catalog import Catalog
from config.session import SessionConfig
from orchestrator.floor import (
    Command,
    EndSession,
    Event,
    FloorManager,
    GiveFloor,
    HumanPartial,
    HumanSpeechEnd,
    HumanSpeechStart,
    ModeratorSpeak,
    Started,
    StopSpeaker,
    Tick,
    TurnFinished,
    UserEnded,
)
from orchestrator.moderator import Moderator, ModeratorAction
from orchestrator.traffic import TrafficController, candidates_from
from orchestrator.turn_player import PlayedTurn, Send, TurnPlayer
from shared.errors import ProviderError
from shared.llm import LLMClient
from shared.participants import HUMAN_ID, MODERATOR_ID
from shared.protocol import (
    ClientEnd,
    ClientMessage,
    ClientMic,
    ClientPlayback,
    ClientStart,
    FloorMsg,
    NoticeMsg,
    ServerMessage,
    SessionEndedMsg,
    TimerMsg,
    UserPartialMsg,
    UtteranceMsg,
)
from shared.transcript import Transcript, Utterance
from voice.phrases import split_phrases
from voice.stt import SpeechToText, SttEvent, SttStream
from voice.tts import AudioClip, TextToSpeech

log = logging.getLogger(__name__)

FIRST_PHRASE_MAX_CHARS = 40  # a short first phrase gets audio playing sooner
SILENCE_FRAME = bytes(3200)  # 100 ms of 16 kHz mono PCM16
FLUSH_FRAMES = 10  # 1 s of silence when the mic turns off, so pending speech finalizes
KEEPALIVE_S = 5.0  # STT closes after 60 s without audio
MAX_STT_RETRIES = 3


class SessionRuntime:
    def __init__(
        self,
        session: SessionConfig,
        catalog: Catalog,
        *,
        llm: LLMClient,
        stt: SpeechToText,
        tts: TextToSpeech,
        send: Send,
        clock: Callable[[], float] = time.monotonic,
        tick_s: float = 0.1,
    ) -> None:
        self._session = session
        self._catalog = catalog
        self._stt = stt
        self._tts = tts
        self._out = send
        self._clock = clock
        self._tick_s = tick_s
        self._style = catalog.styles[session.style]
        self._transcript = Transcript()
        self._drafter = Drafter(llm, session, catalog, clock=clock)
        self._speaker = Speaker(llm, session, catalog)
        self._controller = TrafficController(self._style)
        self._moderator = Moderator(llm, session, catalog)
        self._floor = FloorManager(
            session, catalog, self._transcript, self._controller, self._moderator
        )
        self._voices = {a.id: a.voice for a in session.agents}
        self._voices[MODERATOR_ID] = session.moderator_voice

        self._lock = asyncio.Lock()
        self._ended = asyncio.Event()
        self._t0: float | None = None
        self._player: TurnPlayer | None = None
        self._turn_task: asyncio.Task[None] | None = None
        self._draft_task: asyncio.Task[None] | None = None
        self._draft_again = False
        self._ready: dict[str, tuple[str, AudioClip]] = {}
        self._stream: SttStream | None = None
        self._mic_on = False
        self._last_audio = clock()
        self._partial = ""
        self._speech_start_s = 0.0
        self._utterance_by_stt: dict[int, int] = {}
        self._awaiting_final: dict[int, tuple[float, float]] = {}
        self._last_timer: int | None = None
        self._end_reason: str | None = None

    @property
    def transcript(self) -> Transcript:
        return self._transcript

    @property
    def end_reason(self) -> str | None:
        """Why the session ended (time_up / user_ended), or None if it hasn't."""
        return self._end_reason

    async def run(self) -> None:
        """Run until the session ends (or the task is cancelled on disconnect)."""
        tasks = [asyncio.create_task(self._stt_loop()), asyncio.create_task(self._tick_loop())]
        try:
            await self._ended.wait()
        finally:
            for task in [*tasks, self._turn_task, self._draft_task]:
                if task and task is not asyncio.current_task():
                    task.cancel()
            await asyncio.gather(*(t for t in tasks if t), return_exceptions=True)

    async def on_client(self, message: ClientMessage) -> None:
        match message:
            case ClientStart():
                if self._t0 is None:
                    self._t0 = self._clock()
                    await self._dispatch(Started(now=0.0))
                    await self._send_timer()
            case ClientMic(on=on):
                self._mic_on = on
                if not on:
                    for _ in range(FLUSH_FRAMES):
                        await self._send_audio(SILENCE_FRAME)
            case ClientPlayback(phrase_id=phrase_id, state=state):
                if self._player:
                    self._player.on_playback(phrase_id, state)
            case ClientEnd():
                await self._dispatch(UserEnded(now=self._now()))

    async def on_audio(self, pcm: bytes) -> None:
        if self._mic_on:
            await self._send_audio(pcm)

    # --- floor manager plumbing -------------------------------------------------------

    def _now(self) -> float:
        return 0.0 if self._t0 is None else self._clock() - self._t0

    async def _dispatch(self, event: Event) -> None:
        async with self._lock:
            for command in self._floor.handle(event):
                await self._execute(command)

    async def _execute(self, command: Command) -> None:
        match command:
            case GiveFloor(speaker_id=speaker_id):
                await self._send(FloorMsg(speaker_id=speaker_id))
                if speaker_id != HUMAN_ID:
                    self._log_pick(speaker_id)
                    self._start_turn(self._agent_turn(speaker_id))
            case ModeratorSpeak(action=action):
                await self._send(FloorMsg(speaker_id=MODERATOR_ID))
                self._start_turn(self._moderator_turn(action))
            case StopSpeaker(speaker_id=speaker_id):
                if self._player and self._player.speaker_id == speaker_id:
                    await self._player.stop()
            case EndSession(reason=reason):
                self._end_reason = reason
                await self._send(SessionEndedMsg(reason=reason))
                self._ended.set()

    def _log_pick(self, agent_id: str) -> None:
        fresh = len(self._transcript)
        summary = ", ".join(
            f"{d.agent_id}:{d.urge:.2f}" + ("" if d.text and d.transcript_len == fresh else "-")
            for d in self._drafter.drafts.values()
        )
        log.info("t=%.1fs floor -> %s | %s", self._now(), agent_id, summary)

    # --- turns --------------------------------------------------------------------------

    def _start_turn(self, turn: Coroutine[Any, Any, None]) -> None:
        self._turn_task = asyncio.create_task(turn)

    def _new_player(self, speaker_id: str) -> TurnPlayer:
        self._player = TurnPlayer(
            speaker_id, self._voices[speaker_id], self._tts, self._send, clock=self._now
        )
        return self._player

    async def _agent_turn(self, agent_id: str) -> None:
        player = self._new_player(agent_id)
        draft = self._drafter.take(agent_id)
        if draft is None or not draft.text:
            draft = await self._drafter.draft_now(agent_id, self._transcript)
        ready = self._ready.pop(agent_id, None)
        if ready:
            player.ready = {ready[0]: ready[1]}
        said = draft.text

        async def phrases() -> AsyncIterator[str]:
            for phrase in split_phrases(said, FIRST_PHRASE_MAX_CHARS):
                yield phrase
            async for phrase in self._speaker.expand(agent_id, said, self._transcript):
                yield phrase

        played = await player.play(phrases()) if said else _nothing(self._now())
        await self._finish_turn(agent_id, played)

    async def _moderator_turn(self, action: ModeratorAction) -> None:
        player = self._new_player(MODERATOR_ID)
        text = await self._moderator.line(action, self._transcript)

        async def phrases() -> AsyncIterator[str]:
            for phrase in split_phrases(text):
                yield phrase

        await self._finish_turn(MODERATOR_ID, await player.play(phrases()))

    async def _finish_turn(self, speaker_id: str, played: PlayedTurn) -> None:
        self._player = None
        if played.text:
            utterance = Utterance(
                speaker_id=speaker_id,
                text=played.text,
                start_s=played.start_s,
                end_s=played.end_s,
                interrupted=played.interrupted,
            )
            await self._add_utterance(utterance)
        await self._dispatch(TurnFinished(now=self._now(), speaker_id=speaker_id))
        if self._floor.floor is None and not self._floor.ended:
            await self._send(FloorMsg(speaker_id=None))

    async def _add_utterance(self, utterance: Utterance) -> int:
        index = self._transcript.add(utterance)
        await self._send(UtteranceMsg(index=index, utterance=utterance))
        self._kick_drafts()
        return index

    # --- drafting -----------------------------------------------------------------------

    def _kick_drafts(self) -> None:
        self._draft_again = True
        if self._draft_task is None or self._draft_task.done():
            self._draft_task = asyncio.create_task(self._draft_loop())

    async def _draft_loop(self) -> None:
        while self._draft_again:
            self._draft_again = False
            floor = self._floor.floor
            speaking = floor if floor not in (None, HUMAN_ID, MODERATOR_ID) else None
            await self._drafter.refresh(self._transcript, speaking_id=speaking, force=True)
            await self._presynthesize()

    async def _presynthesize(self) -> None:
        """Synthesize the likely next speaker's first phrase so its turn starts instantly."""
        drafts = self._drafter.drafts
        candidates = candidates_from(self._session, self._catalog, drafts, len(self._transcript))
        predicted = self._controller.next_speaker(candidates, self._transcript, self._now())
        draft = drafts.get(predicted or "")
        if predicted is None or draft is None or not draft.text:
            return
        first = split_phrases(draft.text, FIRST_PHRASE_MAX_CHARS)[0]
        cached = self._ready.get(predicted)
        if cached and cached[0] == first:
            return
        try:
            self._ready[predicted] = (
                first,
                await self._tts.synthesize(first, self._voices[predicted]),
            )
        except (ProviderError, ValueError) as exc:
            log.warning("Pre-synthesis failed for %s: %s", predicted, exc)

    # --- speech-to-text -----------------------------------------------------------------

    async def _stt_loop(self) -> None:
        failures = 0
        while not self._ended.is_set():
            try:
                async with self._stt.open() as stream:
                    self._stream = stream
                    failures = 0
                    async for event in stream.events():
                        await self._on_stt(event)
            except ProviderError as exc:
                log.warning("Speech-to-text connection failed: %s", exc)
            finally:
                self._stream = None
            failures += 1
            if failures > MAX_STT_RETRIES:
                await self._send(NoticeMsg(message="Voice input is unavailable right now."))
                return
            await asyncio.sleep(1)

    async def _on_stt(self, event: SttEvent) -> None:
        now = self._now()
        idx = event.utterance_idx if event.utterance_idx is not None else -1
        match event.kind:
            case "speech_start":
                self._partial = ""
                self._speech_start_s = now
                await self._dispatch(HumanSpeechStart(now=now))
            case "partial":
                self._partial = event.text
                await self._send(UserPartialMsg(text=event.text))
                await self._dispatch(HumanPartial(now=now, text=event.text))
            case "speech_end":
                await self._on_speech_end(idx, now)
            case "final":
                await self._on_final(idx, event.text)
            case "error" if event.fatal:
                log.warning("Speech-to-text error: %s", event.text)

    async def _on_speech_end(self, idx: int, now: float) -> None:
        had_floor = self._floor.floor == HUMAN_ID
        text, self._partial = self._partial.strip(), ""
        await self._dispatch(HumanSpeechEnd(now=now))
        if not text:
            self._awaiting_final[idx] = (self._speech_start_s, now)
        elif had_floor or len(text.split()) >= self._style.interrupt_min_words:
            await self._add_human(idx, text, self._speech_start_s, now)

    async def _on_final(self, idx: int, text: str) -> None:
        text = text.strip()
        if not text:
            return
        if idx in self._utterance_by_stt:
            index = self._utterance_by_stt[idx]
            updated = self._transcript.utterances[index].model_copy(update={"text": text})
            self._transcript.replace(index, updated)
            await self._send(UtteranceMsg(index=index, utterance=updated))
        elif idx in self._awaiting_final:
            start, end = self._awaiting_final.pop(idx)
            await self._add_human(idx, text, start, end)

    async def _add_human(self, idx: int, text: str, start: float, end: float) -> None:
        utterance = Utterance(speaker_id=HUMAN_ID, text=text, start_s=start, end_s=end)
        self._utterance_by_stt[idx] = await self._add_utterance(utterance)

    async def _send_audio(self, pcm: bytes) -> None:
        if self._stream is None:
            return
        try:
            await self._stream.send_audio(pcm)
            self._last_audio = self._clock()
        except ProviderError as exc:
            log.warning("Could not send audio to speech-to-text: %s", exc)

    # --- clock --------------------------------------------------------------------------

    async def _tick_loop(self) -> None:
        while not self._ended.is_set():
            if self._t0 is not None:
                candidates = candidates_from(
                    self._session, self._catalog, self._drafter.drafts, len(self._transcript)
                )
                await self._dispatch(Tick(now=self._now(), candidates=candidates))
                await self._send_timer()
                if not self._mic_on and self._clock() - self._last_audio >= KEEPALIVE_S:
                    await self._send_audio(SILENCE_FRAME)
            await asyncio.sleep(self._tick_s)

    async def _send_timer(self) -> None:
        remaining = max(0, math.ceil(self._session.duration_minutes * 60 - self._now()))
        if remaining != self._last_timer:
            self._last_timer = remaining
            await self._send(TimerMsg(remaining_s=remaining))

    async def _send(self, message: ServerMessage) -> None:
        try:
            await self._out(message)
        except Exception as exc:  # the browser may already have disconnected
            log.warning("Could not send %s: %s", type(message).__name__, exc)


def _nothing(now: float) -> PlayedTurn:
    return PlayedTurn(text="", interrupted=False, start_s=now, end_s=now)
