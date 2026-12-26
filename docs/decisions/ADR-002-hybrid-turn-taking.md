# ADR-002: Hybrid turn-taking (traffic controller)

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

Picking the next speaker with a fresh LLM call every turn adds a second or
more of delay. Fixed rules alone make turns feel mechanical. We want natural
turns and interruptions without an LLM call on the critical path.

## Decision

**The LLM prepares in the background; rules decide at speaking time.**

### 1. Background drafting

While anyone speaks, each AI participant keeps up to date:

- a **draft**: 1–2 sentences, expanded only if the agent wins the turn
- an **urge** score from 0 to 1: how much it wants to respond to what was just
  said

Redrafts are triggered at phrase and turn boundaries (an STT `transcript.final`
or the end of an agent's phrase), at most once every 4–5 s per agent. The agent
that's currently speaking is not redrafted. To stay under the rate limit, one
batched call scores every agent's urge, and full drafts are made only for the
top 1–2 candidates. Prompts begin with the same fixed text every call, so the
repeated part is billed at Sarvam's cached-input rate.

### 2. Rule-based pick

At every turn gap or phrase boundary, the controller picks the next speaker in
milliseconds:

```
score = w1*urge + w2*aggression + w3*participation + w4*time_since_last_spoke
        - w5*recent_floor_share
```

`participation` is the preset's base participation plus the personality's shift, so
passive agents score lower. The weights live in `config/data/styles.yaml`.

Two hard rules sit on top of the score:

- The last speaker never goes again while another agent is eligible.
- In Diplomatic style, a human bid always wins (`human_always_wins`).

### 3. Speaking immediately

The audio for the leading candidate's first sentence is generated ahead of
time. When that candidate wins, playback starts at once, and the expansion
streams from the LLM while the first sentence plays.

Latency targets:

- **Agent → agent:** under 500 ms (the next speaker is known before the
  current audio ends).
- **Human → agent:** under 1 s. This is bounded by STT end-of-speech
  detection (`silence_duration_ms`, tuned to about 500 ms).

### 4. Interruptions (hold vs yield)

TTS streams in phrase-sized chunks. At each phrase boundary, if someone else
is speaking, the overlap is classified with rules (no LLM):

| Overlap | How it's detected | Action |
| --- | --- | --- |
| Backchannel | short speech (under ~0.8 s) and words like "hmm / right / yeah / okay" | ignore, keep talking |
| Cooperative | agreement words ("exactly", "yes and") | keep talking |
| Competitive bid | longer speech, or words like "but / no / wait / I disagree / actually" | decide hold or yield |

Hold or yield depends on the speaker's aggression, how much of its point is
left, who's interrupting (Diplomatic style gives the human priority), and
whether the interruption is relevant.

- **Yield:** stop at the phrase boundary, never mid-word. The cut-off text
  stays in context.
- **Hold:** say a short floor-holding line ("let me just finish this"), then
  wrap up quickly.

An interruption by an agent is a controller decision. The interrupting
agent's draft is written against what the current speaker has said so far.

### 5. Styles and modes are config, not code

| Style | Behaviour |
| --- | --- |
| Diplomatic | waits for pauses, mostly yields to bids, the human almost always wins, very short overlaps |
| Heated | can jump in mid-sentence, hold or yield driven by aggression, the human competes like everyone else, longer overlaps |

| Mode | Facilitator | Rules |
| --- | --- | --- |
| Group Discussion | visible **moderator** | mostly quiet. Steps in when the discussion goes stale, calls on whoever has been quiet longest (especially the human), reins in floor hogs, asks for a closing summary. May call the LLM directly, since interjections are rare and a 0.5 s pause is fine |
| Debate | silent **judge** | procedural speech only (topic, openings, timers, rebuttal rounds, result). Strict turn order with a timer. The only interruption allowed is a Point of Information, which the speaker accepts or declines (agents sometimes decline) |

## Consequences

- The traffic controller is the same code in both modes. Only the persona and
  the rules config differ.
- Background drafting spends extra tokens, since most drafts are thrown away.
  That's accepted for up to 3 agents with short drafts.
- Telling overlaps apart with rules is imperfect; that's acceptable for the
  MVP. The thresholds are in config.
- Rate limit: about 60 LLM requests/min on pay-as-you-go is the binding
  limit. The drafting budget is tunable (`drafting.min_interval_s`,
  `drafting.max_full_drafts`).
