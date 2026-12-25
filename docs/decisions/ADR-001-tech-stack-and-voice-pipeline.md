# ADR-001: Tech stack and voice pipeline

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

VoxArena is a hackathon MVP for the Sarvam Year-End Hackathon (Dec 25–30, 2026).
Projects must use Sarvam AI products, and using more of them scores higher.
We need real-time voice with several AI participants, sometimes speaking over
each other, in English for now.

## Decision

| Layer | Choice |
| --- | --- |
| Backend | Python 3.11+, FastAPI, one WebSocket per session |
| Frontend | React + Vite (TypeScript) |
| LLM (agent drafts, moderator) | Sarvam `sarvam-105b-conversations`: reasoning off, streamed |
| LLM (topics, scorer, final report) | Sarvam `sarvam-105b`: reasoning on, JSON-schema output |
| Speech-to-text | Sarvam `saaras:v4` over the realtime WebSocket (`/speech-to-text-realtime/ws`), `stream_type=fast`, 16 kHz `linear16` PCM, ~100 ms chunks |
| Text-to-speech | Sarvam `bulbul:v4-flash`, one distinct voice per participant, one call per phrase. P0 uses the REST endpoint (WAV, 24 kHz), which is simple and has no connection to manage. We switch the adapter to the WebSocket (`/text-to-speech/ws`) if phrase latency is too high. The `TextToSpeech` interface stays the same |
| SDK | `sarvamai` 0.1.54a1 (async client), wrapped behind our own adapters. A pre-release is pinned because `bulbul:v4-flash` voices need 0.1.53 or later, and no stable release has them yet |
| Storage | One JSON file per session (transcript, events, report). No database |
| Language | English (`en-IN`) only for now |

### Voice pipeline: our own, not LiveKit

We build the pipeline ourselves over a FastAPI WebSocket rather than using
LiveKit Agents, because:

- LiveKit runs one active agent per session. Several voices can only take
  turns through handoffs, and Heated mode needs overlapping agents.
- Its adaptive interruption model runs on LiveKit's cloud: it needs cloud
  credentials, is billed after a monthly allowance, and falls back to plain
  voice detection when unavailable.
- Overlaps between agents are decisions our controller makes in code, so
  there's nothing to detect in audio. The only real audio overlap is the
  human, and Sarvam's realtime STT already sends `vad.speech_start`,
  `vad.speech_end` and `transcript.partial` events for that.

### Mic

The user turns the mic on and off with a button. When it's on, audio streams
continuously and Sarvam's voice detection finds speech start and end.

## Consequences

- Fewer moving parts: no SFU, no WebRTC server, a single Python process.
- We write our own playback protocol: the browser plays phrase chunks, mixes
  overlapping speakers with the Web Audio API, and reports which phrase it's
  playing so cut-offs are known exactly.
- We tell backchannels from real bids ourselves, using simple rules
  (see ADR-002).
- Limits we must design around:
  - Pay-as-you-go allows 60 LLM requests/min.
  - Sarvam may reject WebSocket connections opened in a burst, so we open
    them about 300 ms apart.
  - The STT socket closes after 60 s with no audio, so we need a keepalive
    or a reconnect while the mic is off.
