# ADR-003: Evaluation report and session storage

- **Status:** Accepted
- **Date:** 2026-12-26

## Context

The PRD asks for an evidence-backed report after each discussion: 7 user metrics, each
with a score, an explanation, examples and a suggestion, plus a check that each AI
participant played its role. Users also need to come back to past discussions.

## Decision

### Score once, at the end

ADR-002 planned a scorer running in the background during the session. Instead, the report
is generated once, after the session, from the full transcript (`POST
/api/sessions/{id}/report`). This is simpler, has no effect on in-session latency or rate
limits, and the evaluation needs the whole discussion anyway.

### Measured stats plus one LLM pass

- `evaluation/metrics.py` computes stats from the transcript in code: turns, talk time and
  share, words per minute, filler words, interruptions made and received, and who spoke
  first.
- `evaluation/scorer.py` makes one LLM call with the transcript (numbered lines), the
  stats, the metric definitions (`evaluation/data/metrics.yaml`) and the agents' configured
  roles. The call returns user metric scores with evidence, agent reviews and a ranking.

### Model and output format, decided by a live comparison

We compared four options on a real transcript:

| Option | Result |
| --- | --- |
| `sarvam-105b` with a JSON schema | Empty or all-zero output |
| `sarvam-105b` without a schema | Reasoning used the whole 4,096-token budget, so the reply was empty |
| `sarvam-105b-conversations` with a schema | The JSON came back nested inside a string |
| **`sarvam-105b-conversations`, JSON shape written in the prompt** | **Valid every time, about 3 s** |

We use the last option. The example shape uses `<…>` placeholders rather than numbers,
because example values were copied straight into the scores.

### Trust, but verify

- **Evidence:** a quote is kept only if, ignoring case and punctuation, it appears in the
  user's own transcript line at the given line number. Otherwise it's dropped.
- **Line numbers and scores:** numeric strings are accepted. Scores are clamped to 0–10.
- **What counts as invalid:** missing metrics, non-numeric scores, or a blank summary,
  explanation or suggestion. An invalid reply is retried; there are 3 attempts in all.
- **If every attempt fails:** the report keeps the measured stats, with
  `ai_available: false`, and the user can regenerate it.
- **If the user never spoke:** the report says so, with no LLM call.

### Storage

`session/store.py` keeps each session as one JSON file in `VOXARENA_DATA_DIR` (default
`data/sessions/`, git-ignored), with an in-memory cache. Each file holds the config,
transcript, end reason and report. Writes are atomic (write to a temp file, then rename).
Session ids are validated as 12 hex characters before touching the filesystem.

## Consequences

- A report takes a few seconds. It's generated once and reused unless regenerated, and a
  per-session lock stops concurrent requests from generating it twice.
- Scores come from one model call: they're consistent across runs (5.6 to 5.9 in testing)
  but not deterministic.
- There's no database, so listing sessions reads every file. That's fine at MVP scale.
