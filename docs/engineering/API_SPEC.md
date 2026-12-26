# VoxArena API

The backend runs on port 8000. In development, the Vite server on port 5173 proxies
`/api`, `/ws` and `/health` to it. Types are defined in `src/config/session.py`
(sessions) and `src/shared/protocol.py` (WebSocket messages). The frontend mirrors them
in `src/ui/src/arena/types.ts`.

## REST

### `GET /health`

Returns `{"status": "ok"}`.

### `GET /api/options`

What the setup screen can offer. The values come from the backend config files:

```json
{
  "categories": [{"id": "current_affairs", "label": "Current affairs"}, "…"],
  "presets": [{"id": "beginner", "label": "Beginner"}, "…"],
  "personalities": [{"id": "assertive", "label": "Assertive"}, "…"],
  "durations": [5, 10],
  "max_agents": 3
}
```

### `POST /api/topics/generate`

Request: `{"category": "technology", "difficulty": "easy" | "medium" | "hard", "kind": "binary" | "open"}`.
Response: a `Topic` (`title`, `category`, `kind`, `difficulty`).

- It uses `sarvam-105b-conversations`. If the model's answers keep failing validation, it
  falls back to a curated topic for that category.
- `422` if the category is unknown or the body is malformed.

### `POST /api/sessions`

Creates a session from the user's setup.

Request (`SessionRequest`):

```json
{
  "topic": {"title": "AI will create more jobs than it destroys", "category": "technology", "kind": "binary", "difficulty": "medium"},
  "duration_minutes": 5,
  "user_stance": "for",
  "user_name": "Priya",
  "style": "diplomatic",
  "agents": [
    {"preset": "advanced", "aggression": 0.8, "personality": "aggressive", "stance": "oppose_user"}
  ]
}
```

| Field | Allowed values |
| --- | --- |
| `topic.kind` | `binary` (argue for or against) or `open` |
| `duration_minutes` | `5` or `10` |
| `user_stance` | `for`, `against` or `independent`. A binary topic needs `for` or `against`; an open topic forces `independent` |
| `agents` | 1–3 agents |
| `agents[].preset` | `beginner`, `intermediate` or `advanced` |
| `agents[].aggression` | 0 to 1 |
| `agents[].personality` | `assertive`, `aggressive`, `passive` or `neutral` |
| `agents[].stance` | `support_user`, `oppose_user` or `independent` |

Response `201`:

```json
{"session_id": "3f9c2a7b1d4e", "config": { "...": "SessionConfig" }}
```

The returned `SessionConfig` gives each agent an `id` (`agent-1`…), a `name`, a `voice`
and a resolved `stance` (`for`, `against` or `independent`). It also includes
`moderator_voice`.

Errors:

- `422` with `detail` as a string when the setup is invalid. For example: no agent
  opposes the user on a binary topic, or `independent` was picked for a binary topic.
- `422` with pydantic's error list when the body is malformed.

### `GET /api/sessions`

Lists saved sessions, newest first:

```json
[{"session_id": "…", "created_at": "2026-12-26T18:43:01Z", "topic": "…", "user_name": "Priya",
  "duration_minutes": 5, "ended_reason": "time_up", "overall_score": 6.1}]
```

`ended_reason` is `time_up`, `user_ended`, `disconnected`, or `null` if the session never ran.
`overall_score` is `null` until a report exists.

### `GET /api/sessions/{session_id}`

Returns `session_id`, `created_at`, `config`, `transcript` (a list of utterances),
`ended_reason` and `has_report`. `404` if the session doesn't exist. Sessions are saved as
JSON in `VOXARENA_DATA_DIR` (default `data/sessions/`), so they survive restarts.

### `POST /api/sessions/{session_id}/report`

Generates and saves the evaluation report, or returns the saved one. Add
`?regenerate=true` to generate it again. It takes a few seconds. Response (`Report`):

```json
{
  "generated_at": "…", "ai_available": true, "overall_score": 5.9,
  "summary": "You took the opening turn…", "strengths": ["…"], "improvements": ["…"],
  "metrics": [{"key": "clarity", "label": "Communication clarity", "score": 7,
               "explanation": "…", "evidence": [{"line": 1, "quote": "…"}], "suggestion": "…"}],
  "stats": [{"participant_id": "user", "name": "Priya", "turns": 2, "words": 30, "talk_time_s": 12.4,
             "talk_share": 0.28, "words_per_minute": 140, "filler_count": 0, "fillers_per_100_words": 0,
             "interruptions_made": 1, "times_interrupted": 0, "spoke_first": true}],
  "agent_reviews": [{"agent_id": "agent-1", "name": "Dev", "scores": {"relevance": 9, "...": 0}, "note": "…"}],
  "ranking": [{"participant_id": "agent-1", "name": "Dev", "score": 7, "reason": "…"}]
}
```

- `metrics` covers the 7 PRD metrics in a fixed order.
- `evidence.line` is an index into the session transcript. Every quote has been checked
  to appear in that line.
- If the AI evaluation failed, `ai_available` is `false`, `overall_score` is `null` and
  only `stats` is filled in.
- If the user never spoke, every score is `0` and the summary says so.

### `GET /api/sessions/{session_id}/report`

Returns the saved report. `404` if none has been generated yet.

## WebSocket: `/ws/sessions/{session_id}`

Use one connection per live session. An unknown session id is closed with code `4404`.

### Browser → server

| Message | Meaning |
| --- | --- |
| binary frame | Mic audio: 16 kHz, mono, 16-bit little-endian PCM, about 100 ms per frame. Sent only while the mic is on |
| `{"type": "start"}` | Start the discussion and the timer. Send it after a user click, because browsers only allow audio after one |
| `{"type": "mic", "on": true \| false}` | Mic toggled. Turning it off flushes 1 s of silence so pending speech finalizes |
| `{"type": "playback", "phrase_id": "…", "state": "started" \| "ended"}` | Playback progress for each phrase. The server uses it to know when a turn is over and what was actually heard |
| `{"type": "end"}` | The user ends the discussion early |

A malformed message gets a `notice` reply and is otherwise ignored.

### Server → browser

| Message | Meaning |
| --- | --- |
| `{"type": "phrase", "phrase_id", "speaker_id", "text", "audio_b64", "mime"}` | One sentence to play, in order. `audio_b64` is base64 WAV. It is `null` if TTS failed; show the text and report `ended` after a reading delay |
| `{"type": "stop_speaker", "speaker_id", "after_phrase_id"}` | Finish `after_phrase_id` (stop immediately if `null`) and drop that speaker's queued phrases |
| `{"type": "floor", "speaker_id"}` | Who holds the floor: `user`, `moderator`, `agent-N`, or `null` |
| `{"type": "user_partial", "text"}` | The live, not-yet-final transcript of the user's speech |
| `{"type": "utterance", "index", "utterance"}` | A transcript line (`speaker_id`, `text`, `start_s`, `end_s`, `interrupted`). A later message with the same `index` replaces it, for example when the final transcript corrects the partial |
| `{"type": "timer", "remaining_s"}` | Sent when the whole-second value changes |
| `{"type": "notice", "message"}` | Something degraded, such as a voice failing to load |
| `{"type": "session_ended", "reason"}` | `time_up`, `user_ended` or `error`. The server then closes the socket |

### Typical flow

1. The browser sends `start`. The server replies with `timer`, then `floor: moderator`,
   then the moderator's `phrase`s.
2. The browser plays each phrase and reports `started` and `ended`. After the last
   `ended`, the server sends an `utterance` and the floor frees up.
3. The user turns on the mic. Audio frames lead to `floor: user`, then `user_partial`
   updates, then an `utterance` when the user stops.
4. An agent gets the floor: `floor: agent-1`, then its `phrase`s.
5. If the user cuts in, the server sends `stop_speaker`. The agent's `utterance` comes
   back with `interrupted: true` and contains only what was actually heard.
