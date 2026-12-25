# VoxArena architecture

Why these choices: [ADR-001](../decisions/ADR-001-tech-stack-and-voice-pipeline.md)
(stack and voice pipeline), [ADR-002](../decisions/ADR-002-hybrid-turn-taking.md)
(turn-taking).

## Overview

```
Browser (React + Vite)                         Backend (Python, FastAPI)
┌───────────────────────┐   WebSocket   ┌─────────────────────────────────────────┐
│ mic on/off → PCM 16k  │ ────────────► │ api/ (thin) → session runtime           │
│ playback (Web Audio,  │ ◄──────────── │   ├─ voice/stt   → Sarvam saaras:v4 (WS) │
│  1 track per speaker) │  audio+events │   ├─ orchestrator/traffic controller    │
│ arena UI, report      │               │   ├─ orchestrator/facilitator (mod/judge)│
└───────────────────────┘     REST      │   ├─ agents/ drafter + speaker          │
                          topics, config│   ├─ voice/tts   → Sarvam bulbul (WS)    │
                          report        │   ├─ evaluation/ scorer (background)     │
                                        │   └─ session/ JSON store                 │
                                        └─────────────────────────────────────────┘
```

## Modules (`src/`)

| Module | Responsibility | Key interfaces |
| --- | --- | --- |
| `topics/` | Generate topics by category and difficulty | `TopicGenerator.generate(category, difficulty) -> Topic` |
| `config/` | Session and agent config, presets, styles, modes. Loads YAML | `SessionConfig`, `AgentConfig`, `StyleConfig` |
| `agents/` | Persona prompts, background drafting, expanding a draft into a full turn | `Drafter.refresh(transcript) -> {agent_id: Draft(urge, text)}`, `Speaker.expand(draft) -> AsyncIterator[str]` |
| `orchestrator/` | **Traffic controller** (rule-based pick, hold or yield), **facilitator** (moderator or judge persona), timer, session lifecycle. Coordinates; never debates | `TrafficController.next_speaker(state) -> ParticipantId`, `TrafficController.on_overlap(state, overlap) -> Hold or Yield`, `Facilitator.maybe_interject(state)` |
| `voice/` | STT and TTS adapters, phrase splitting, backchannel rules | `SpeechToText` (events: `speech_start`, `partial`, `final`, `speech_end`), `TextToSpeech.synthesize(phrase, voice) -> bytes` |
| `evaluation/` | Background scorer, audio-derived metrics, final report for the human and every agent, with ranking | `Scorer.update(transcript)`, `Scorer.final_report() -> Report` |
| `session/` | Save and load the transcript, events and report as JSON | `SessionStore` |
| `api/` | REST and WebSocket routes only | see `API_SPEC.md` (to be written) |
| `ui/` | React + Vite frontend (TypeScript). The Vite dev server proxies `/api`, `/ws` and `/health` to the backend on port 8000 | |
| `shared/` | Types (`Utterance`, `ParticipantId`, events), clock, LLM adapter interface | `LLMClient.complete(...)`, `LLMClient.stream(...)` |

Every external service (Sarvam LLM, STT, TTS) sits behind an interface in
`shared/` or `voice/`, with a mock version for tests.

### Adapters (built)

| Interface | File | Sarvam adapter |
| --- | --- | --- |
| `LLMClient` (`complete`, `stream`, optional JSON schema) | `shared/llm.py` | `shared/sarvam_llm.py` (`SarvamLLM`) |
| `SpeechToText` (`open()` returns an `SttStream`: `send_audio`, `events`, `close`) | `voice/stt.py` | `voice/sarvam_stt.py` (`SarvamSTT`, realtime WebSocket, splits audio into frames of at most 16,000 bytes) |
| `TextToSpeech` (`synthesize(text, voice)` returns an `AudioClip`) | `voice/tts.py` | `voice/sarvam_tts.py` (`SarvamTTS`, REST, WAV) |

- Every SDK or network failure becomes a `ProviderError` subclass (`shared/errors.py`):
  `RateLimitedError` (429), `OutOfCreditsError` (402), `ProviderAuthError` (401/403).
  Callers never see SDK exceptions.
- `shared/settings.py` reads `SARVAM_API_KEY`. `shared/sarvam.py` creates the client.
- The fake SDK clients used in tests are in `tests/fakes/sarvam.py`.

## Session runtime: one turn

1. **The human speaks** (mic on). The browser sends about 100 ms PCM frames to
   the server, which forwards them to the STT socket.
2. STT sends `speech_start`, then `partial` and `final` transcripts, then
   `speech_end`. Each `final` is appended to the transcript.
3. **Drafting runs in the background.** Each `final` (debounced) triggers
   `Drafter.refresh`: one batched call scores every agent's urge, and full
   drafts are made for the top 1–2 agents. The leading candidate's first
   sentence is synthesized ahead of time.
4. **The turn gap.** When `speech_end` arrives (or an agent's audio ends),
   `TrafficController.next_speaker` scores the candidates in milliseconds.
5. **The winner speaks.** Its pre-synthesized first sentence plays right away
   while `Speaker.expand` streams the rest. Each sentence goes to TTS, then to
   the browser as a phrase chunk.
6. **Overlap.** If `speech_start` arrives while an agent is speaking, the
   controller classifies the overlap at the next phrase boundary
   (backchannel, cooperative or competitive) and decides hold or yield.
   Yielding stops at the boundary, using the browser's playback report to know
   exactly what was said.
7. The **facilitator** checks the state after each turn: staleness, quiet
   participants, floor hogs, time left. It speaks only when needed.
8. The **scorer** updates every N turns in the background. When the timer runs
   out: the facilitator closes, the scorer writes the final report, and the
   session is saved.

## Config (data, not code)

```
src/config/data/
├── presets.yaml     # Beginner / Intermediate / Advanced → knowledge, reasoning, argument quality
├── styles.yaml      # diplomatic / heated → controller weights, overlap thresholds, human bonus
├── modes.yaml       # group_discussion / debate → facilitator persona, turn rules, POI
├── voices.yaml      # participant → bulbul voice
└── drafting.yaml    # min_interval_s, max_full_drafts, draft length
src/agents/prompts/  # persona, draft, expand, urge-batch templates
src/orchestrator/prompts/  # moderator and judge templates
src/evaluation/prompts/    # scorer and report templates
```

Each agent has an **intelligence** dial (from its preset), an **aggression**
dial (0–1, set on its own) and a **personality**.

## Budgets

**Latency:**

| Transition | Target | Main limit |
| --- | --- | --- |
| Agent → agent | under 500 ms | none: the next speaker and audio are ready before the current audio ends |
| Human → agent | under 1 s | STT end-of-speech detection (`silence_duration_ms` about 500 ms) and how fresh the draft is |
| Facilitator interjection | about 1.5 s | direct LLM call (acceptable, it's rare) |

**Rate limit:** pay-as-you-go allows 60 LLM requests/min (Pro allows 200).
The plan for a 3-agent session:

| Call | Requests/min |
| --- | --- |
| Batched urge scoring | about 12 |
| Full drafts | about 12–20 |
| Expansions | about 6 |
| Facilitator | about 2 |
| Scorer | about 1 |
| **Total** | **about 35–40** |

**Cost:** about ₹25 per 10-minute session (rough estimate).

## Failure handling

- **LLM call fails or times out:** keep the last draft, or skip the agent this
  turn. The session goes on.
- **TTS fails:** show the text in the UI and move on.
- **STT socket drops** (including the 60 s timeout while the mic is off):
  reconnect, and send keepalive pings while idle.
- **429 rate limit:** back off and stretch `drafting.min_interval_s`.
  **402 (out of credits):** end the session cleanly with a partial report.

## Phases

| Phase | Scope |
| --- | --- |
| **P0** (demo) | Group Discussion, Diplomatic style, traffic controller with drafting, moderator, mic toggle, timer, transcript, scorer report, topic generator |
| **P1** | Heated style, hold or yield on interruptions, agents overlapping each other |
| **P2** | Debate mode with judge, strict turn order, Points of Information |
