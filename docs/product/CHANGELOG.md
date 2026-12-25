# Changelog

## 2026-12-25

- Named the product VoxArena.
- ADR-001: Python + FastAPI backend, React + Vite frontend, Sarvam LLM, STT (`saaras:v4`) and TTS (`bulbul:v4-flash`). Own WebSocket voice pipeline, no LiveKit. English only. Mic on/off toggle.
- ADR-002: hybrid turn-taking. The LLM drafts in the background; a rule-based traffic controller picks speakers and decides hold or yield on interruptions. Diplomatic and Heated styles. Group Discussion (moderator) and Debate (judge) modes.
- ARCHITECTURE.md: modules, turn flow, config layout, latency and rate budgets, phases P0–P2.
- Added `.env.example` and `.gitignore`.
- P0 setup:
  - Python project (`pyproject.toml`, FastAPI, ruff, mypy strict, pytest).
  - Module layout in `src/` and `tests/`.
  - `/health` route.
  - React + Vite frontend in `src/ui` with a backend status check.
- Sarvam adapters behind interfaces, with mocked tests:
  - LLM (`complete`, `stream`, JSON schema)
  - realtime STT (`saaras:v4`)
  - TTS (`bulbul:v4-flash`, REST per phrase)
- Provider errors are mapped to `ProviderError` subclasses.
