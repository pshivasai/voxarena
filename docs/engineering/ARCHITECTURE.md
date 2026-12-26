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
| `evaluation/` | Measured stats and the end-of-session report for the human and every agent, with ranking | `compute_stats(...)`, `Scorer.evaluate(session, transcript) -> Report` |
| `session/` | Save and load sessions (config, transcript, report) as JSON | `SessionStore.create/get/save/list` |
| `api/` | REST and WebSocket routes only | see [`API_SPEC.md`](API_SPEC.md) |
| `ui/` | React + Vite frontend (TypeScript). The Vite dev server proxies `/api`, `/ws` and `/health` to the backend on port 8000 | |
| `shared/` | Types (`Utterance`, `ParticipantId`, events), clock, LLM adapter interface | `LLMClient.complete(...)`, `LLMClient.stream(...)` |

Every external service (Sarvam LLM, STT, TTS) sits behind an interface in
`shared/` or `voice/`, with a mock version for tests.

### Built so far

**Adapters**

| Interface | File | Sarvam adapter |
| --- | --- | --- |
| `LLMClient` (`complete`, `stream`, optional JSON schema) | `shared/llm.py` | `shared/sarvam_llm.py` (`SarvamLLM`) |
| `SpeechToText` (`open()` returns an `SttStream`: `send_audio`, `events`, `close`) | `voice/stt.py` | `voice/sarvam_stt.py` (`SarvamSTT`, realtime WebSocket, splits audio into frames of at most 16,000 bytes) |
| `TextToSpeech` (`synthesize(text, voice)` returns an `AudioClip`) | `voice/tts.py` | `voice/sarvam_tts.py` (`SarvamTTS`, REST, WAV) |

- Every SDK or network failure becomes a `ProviderError` subclass (`shared/errors.py`):
  `RateLimitedError` (429), `OutOfCreditsError` (402), `ProviderAuthError` (401/403).
  Callers never see SDK exceptions.
- `shared/settings.py` reads `SARVAM_API_KEY`. `shared/sarvam.py` creates the client.
- The fake SDK clients used in tests are in `tests/fakes/sarvam.py`. They check each call
  against the real SDK method signature. `tests/fakes/llm.py` is a fake `LLMClient`.

**Core logic (steps 1–4)**

| Piece | File | Interface |
| --- | --- | --- |
| Transcript | `shared/transcript.py` | `Transcript` (`add`, `recent`, `last`, `last_spoke_at`, `speaking_time`, `total_speaking_time`), `format_for_prompt` |
| Participant ids | `shared/participants.py` | `HUMAN_ID = "user"`, `MODERATOR_ID = "moderator"` |
| Topic | `shared/topic.py` | `Topic(title, category, kind: binary or open, difficulty)` |
| Prompt templates | `shared/prompts.py` | `render(path, **values)` (Markdown with `$placeholders`) |
| Catalog | `config/catalog.py` | `load_catalog()` reads presets, personalities, styles, voices and drafting from `config/data/*.yaml` |
| Session config | `config/session.py` | `build_session(SessionRequest, Catalog) -> SessionConfig` |
| Topic generator | `topics/generator.py` | `TopicGenerator.generate(category, difficulty, kind)`, `custom_topic(title, kind)`, `list_categories()` |
| Persona | `agents/persona.py` | `build_persona(agent, session, catalog)` |
| Drafter | `agents/drafter.py` | `Drafter.refresh(transcript, speaking_id=)` returns `{agent_id: Draft(urge, text, transcript_len)}`; `take(agent_id)` |
| Speaker | `agents/speaker.py` | `Speaker.expand(agent_id, said, transcript)` yields phrases |
| Phrase splitter | `voice/phrases.py` | `PhraseSplitter.feed(text)` and `flush()` |
| Traffic controller | `orchestrator/traffic.py` | `TrafficController.next_speaker(candidates, transcript, now_s, human_bidding=)`; `candidates_from(session, catalog, drafts)` |

How these behave:

- **`build_session`:**
  - Gives each agent an id (`agent-N`), a name and a voice from `voices.yaml`.
  - Resolves "support / oppose / independent" into for, against or independent.
    Independent agents on a for/against topic alternate sides, starting opposite the user.
  - Rejects a for/against topic where no agent opposes the user.
  - On an open topic, everyone is independent.
- **Topic generator:** `sarvam-105b-conversations` with a small JSON schema. In a live
  test, `sarvam-105b` returned 4 junk titles out of 4. Labels like "Topic 1:" are
  stripped. A reply is rejected if it isn't JSON, is shorter than 10 characters, or looks
  like a placeholder ("...", "template"). It tries 3 times, then picks a curated topic
  from `topics/data/topics.yaml`.
- **Drafter:**
  - One batched urge call scores all agents with `sarvam-105b-conversations`. Returned ids
    are matched leniently, because the model sometimes echoes `"agent-1 (Dev)"`.
  - The top `max_full_drafts` agents then draft in parallel.
  - Each agent refreshes at most once every `min_interval_s`. The agent currently speaking
    is skipped.
  - If the urge call fails, previous urges are kept (0.5 at the start). If a draft fails,
    that agent simply has no draft.
- **Prompts** (`agents/prompts/*.md`) take their length limits from each preset's
  `draft_instruction` and `continue_instruction`.
- **Speaker:** if the LLM fails mid-turn, the turn ends quietly.
- **Traffic controller:**
  - `score = w.urge·urge + w.aggression·aggression + w.participation·participation
    + w.time_since_spoke·(quiet time ÷ window) − w.floor_share·floor share`.
  - Agents with no draft, or with urge below `min_urge_to_speak`, are skipped.
  - The last speaker can't go again if anyone else is eligible. This is a hard rule, not
    a weight.
  - A human bid wins when the style sets `human_always_wins`.
  - Ties go to the lowest id.

**Live session (steps 5–6)**

| Piece | File | Role |
| --- | --- | --- |
| Moderator | `orchestrator/moderator.py` | `step_in_action` (invite whoever has been quiet longest, or add a new angle), `hog_action` (redirect a floor hog), `line(action)`. Opening, invite, redirect, time-warning and closing lines are templates (`orchestrator/prompts/moderator_lines.yaml`). New angles come from the LLM, with a fallback line |
| Floor manager | `orchestrator/floor.py` | Pure state machine: takes events (`Started`, `HumanSpeechStart`, `HumanPartial`, `HumanSpeechEnd`, `TurnFinished`, `Tick`, `UserEnded`) and returns commands (`GiveFloor`, `ModeratorSpeak`, `StopSpeaker`, `EndSession`) |
| Turn player | `orchestrator/turn_player.py` | Sends one speaker's phrases (TTS, or pre-synthesized audio) and tracks browser playback. `stop()` cuts after the phrase that's playing. Returns what was actually heard |
| Session runtime | `orchestrator/runtime.py` | Async layer for one session: STT loop (reconnects), 100 ms tick loop, drafting loop, turns, keepalive |
| Protocol | `shared/protocol.py` | WebSocket message models |
| Session store | `session/store.py` | One JSON file per session in `VOXARENA_DATA_DIR`: config, transcript, end reason, report. The WebSocket route saves the transcript when a session ends |
| API | `api/app.py`, `api/sessions.py`, `api/ws.py`, `api/services.py` | `create_app(services=)`. Sarvam services are built lazily on first use, so tests pass fakes |
| Arena UI | `ui/src/arena/` | `useArena` hook, `Mic` (AudioWorklet `public/pcm-worklet.js` producing 16 kHz PCM16), `PhrasePlayer` (ordered WAV playback with start/end reports), `Arena` view |
| Setup UI | `ui/src/setup/` | `Setup`: name, topic (generated or typed, debate or open), duration, your side, and 1–3 `AgentCard`s (level, personality, aggression, position). Options come from `GET /api/options`. Start is blocked if nobody disagrees with you on a debate topic. `App.tsx` switches between setup, arena and report |

Floor rules (thresholds are in `styles.yaml` and `moderation.yaml`):

- **Opening:** the session opens with the moderator, who invites the human. Agents then
  hold back for `invite_wait_s`.
- **Taking the floor:** a free floor goes to the human the moment they speak. Otherwise,
  after `turn_gap_s`, the order is: time warning, then a pending invite, then a hog
  redirect, then the traffic controller's pick, then the moderator stepping in (after
  `silence_before_moderator_s` of dead air).
- **Moderator gap:** moderator interjections are at least `min_gap_s` apart. The
  scripted open, time-warning and close lines don't count toward the gap.
- **Interrupting:** the human interrupts an agent after `interrupt_min_speech_s` of
  speech, or once a partial reaches `interrupt_min_words`. Shorter speech is treated as
  a backchannel: it's ignored and not added to the transcript.
- **Time-up:** the current agent is stopped, a speaking human gets `closing_grace_s` to
  finish, then the moderator closes and the session ends.

How the runtime uses drafts:

- Every new utterance forces a draft refresh, skipping the throttle.
- A draft only counts as ready if it was written after the latest utterance, so agents
  never answer stale context.
- The predicted next speaker's first phrase is pre-synthesized.
- The user's turn ends at STT `speech_end`, using the latest partial. The `final`
  transcript replaces that text about 200 ms later.

**Evaluation (steps 8–9, see [ADR-003](../decisions/ADR-003-evaluation-and-storage.md))**

| Piece | File | Role |
| --- | --- | --- |
| Report model | `evaluation/report.py` | `Report`, `MetricScore`, `Evidence`, `ParticipantStats`, `AgentReview`, `RankEntry` |
| Metrics | `evaluation/metrics.py` | `compute_stats(transcript, session)`, `count_fillers`. Metric definitions, filler words and scoring models live in `evaluation/data/metrics.yaml` |
| Scorer | `evaluation/scorer.py` | `Scorer.evaluate(session, transcript) -> Report`. One `sarvam-105b-conversations` call, with the JSON shape written into the prompt (`evaluation/prompts/evaluate.md`). Evidence is checked against the user's own lines. Up to 3 attempts, then a stats-only fallback |
| Report UI | `ui/src/report/` | `ReportView` (overall score, strengths and improvements, metric cards with quotes and tips, ranking, stats table, agent reviews, transcript) and `PastSessions` (home page list) |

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

**Measured on the live API (2026-12-26)**, from a home connection through our adapters:

| Call | Measured |
| --- | --- |
| `sarvam-105b-conversations`, streamed | first token 145–210 ms, a 2-sentence reply done in 280–370 ms |
| `sarvam-105b-conversations`, complete | 500–570 ms for 2 sentences |
| `sarvam-105b` with JSON schema | about 500 ms. Once it returned placeholder values (`"..."`), so structured output must be validated and retried |
| `bulbul:v4-flash` REST, per phrase | 11 characters: 250–600 ms. 49 characters: 480–1,100 ms. 83 characters: 820–880 ms. Time grows with length, because REST returns the whole clip |
| `saaras:v4` realtime | `speech_start` about 260 ms after speech begins. Partials about every 300 ms. `speech_end` about 570 ms after speech stops (`silence_duration_ms=500`). `final` about 200 ms after `speech_end` |

What this means:

- **Human → agent:** about 0.6 s from when the user stops to `speech_end`, plus the
  turn pick, plus pre-synthesized audio. That fits the 1 s target. Trigger the
  pick on `speech_end` using the latest partial; don't wait for `final`, which
  comes about 200 ms later.
- **Agent first audio without pre-synthesis:** LLM first sentence (about 300 ms)
  plus TTS for that sentence (about 850 ms) is roughly 1.2 s. Pre-synthesizing
  the leading candidate's first phrase is required.
- **Later phrases:** synthesizing one sentence (under 1 s) is much faster than
  playing it (about 5 s), so REST TTS keeps up. Switch to the TTS WebSocket only
  if first-phrase latency becomes a problem.

**Measured end to end (2026-12-26)**, with the real server, Sarvam and a scripted browser:
human → first agent audio took 1.4–1.9 s. The breakdown:

| Step | Time |
| --- | --- |
| STT `speech_end` | about 0.5 s |
| Parallel urge scoring and drafting | about 0.5 s |
| TTS for the short first phrase | about 0.3 s |

The next improvement would be speculative drafting from partial transcripts while the user
is still speaking.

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
