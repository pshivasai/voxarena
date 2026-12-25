# AGENTS.md

## Project

VoxArena: an AI-powered, voice-based group discussion (GD) simulator.
A user picks a topic, configures 1–3 AI participants, holds a timed voice
discussion with them (an orchestrator manages the turns), and gets an
evidence-backed evaluation report at the end.

This is a **hackathon MVP**. Working end-to-end beats clever. Don't over-engineer.

## Read before starting a task

Read only what the task needs, but never skip the first two:

1. `docs/product/PRD.md`: what we're building and the MVP scope (section 8).
2. `docs/engineering/ARCHITECTURE.md`: modules and how they talk to each other.
3. `docs/product/CHANGELOG.md`: what changed recently.
4. `docs/decisions/`: past technical decisions (tech stack, voice pipeline).
5. `docs/engineering/API_SPEC.md` / `DATABASE_SCHEMA.md`: if the task touches APIs or data.
6. The existing code in the area you are changing.

If a doc is missing or contradicts the code, say so instead of guessing.

## Commands

Run from the repo root.

- Install: `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"` and `npm --prefix src/ui install`
- Run dev: `.venv/bin/uvicorn api.app:app --app-dir src --reload --port 8000` and `npm --prefix src/ui run dev` (UI at http://localhost:5173, proxies `/api`, `/ws`, `/health` to the backend)
- Run all tests: `.venv/bin/pytest`
- Run one test file: `.venv/bin/pytest tests/voice/test_sarvam_stt.py`
- Lint / format / type-check: `.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy`; UI: `npm --prefix src/ui run lint && npm --prefix src/ui run build`

## Workflow: Plan → Tests → Implement → Verify & Fix

Follow these four steps for every feature or bug fix.

### 1. Plan

- Restate the task in 1–2 lines and list the files you expect to touch.
- Describe the approach, edge cases, and anything you're unsure about.
- For anything non-trivial (new module, API/schema change, new dependency,
  more than ~3 files), **stop and wait for approval** before writing code.
- Small, obvious fixes can go straight to step 2.

### 2. Tests first

- Write or update tests that describe the expected behaviour **before**
  writing the implementation.
- Run them and confirm they fail for the right reason.
- Cover the happy path, at least one edge case, and one failure case.
- Mock external services (LLM, speech-to-text, text-to-speech). Tests must
  not need API keys, network or a microphone.

### 3. Implement

- Write the smallest change that makes the tests pass.
- Stay inside the task's scope. Note unrelated issues; don't fix them.
- Follow the code organisation rules below.

### 4. Verify & fix

- Run the relevant tests, then the full suite, then lint/type-check.
- If anything fails, fix the cause and re-run. Never weaken, skip or
  delete a test just to get green.
- If stuck after 3 attempts on the same failure, stop and report what you
  tried and what you think is wrong.
- Update docs (see Documentation rules).
- Finish with a short report:
  - what changed and why
  - files modified or added
  - test results
  - open issues / follow-ups

## Code organisation

Organise `src/` by feature module, matching the PRD components:

```
src/
├── topics/        # topic generator + categories
├── config/        # session + agent configuration (positions, presets, aggressiveness)
├── agents/        # AI participant: persona, prompt building, response generation
├── orchestrator/  # turn-taking, timer, session lifecycle (coordinates, never debates)
├── voice/         # speech-to-text and text-to-speech adapters
├── evaluation/    # transcript analysis + user/agent scoring
├── session/       # transcript + report storage
├── api/           # HTTP/WebSocket routes (thin layer, no business logic)
├── ui/            # frontend
└── shared/        # types, constants, utilities used by 2+ modules
```

Mirror this layout in `tests/` (e.g. `tests/orchestrator/...`).

Rules:

- One responsibility per module. Modules talk through small, typed interfaces.
- Keep business logic out of API routes and UI components.
- Wrap every external service (LLM, STT, TTS) behind an interface in its
  own adapter, so providers can be swapped or mocked.
- Keep agent prompts and personality presets in data/config files,
  not inline in logic.
- Small functions and files. Clear names over comments. No dead code.
- Handle STT/TTS/LLM failures gracefully: a failed call must not crash the session.

## Guardrails

- Don't add dependencies without saying why in the plan.
- Don't change API contracts or the DB schema without approval.
- Never hardcode secrets. Use environment variables and keep `.env.example` updated.
- Don't implement features outside the MVP scope (PRD section 8) unless asked.

## Documentation rules

- `CHANGELOG.md`: add an entry for every meaningful change.
- `ARCHITECTURE.md`: update when modules, data flow or interfaces change.
- `API_SPEC.md` / `DATABASE_SCHEMA.md`: update together with the code change.
- `docs/decisions/ADR-XXX-*.md`: add a new ADR for any significant technical choice.
- `PRD.md`: only update when product requirements change, and only when asked.
