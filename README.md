# VoxArena

Practise group discussions and debates by voice, with AI participants who have different
knowledge levels, opinions and temperaments. Built for the Sarvam Year-End Hackathon with
Sarvam's LLM, speech-to-text and text-to-speech.

## Setup

Needs Python 3.11+ and Node 20+.

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
npm --prefix src/ui install
cp .env.example .env   # then add your SARVAM_API_KEY
```

## Run

```bash
.venv/bin/uvicorn api.app:app --app-dir src --reload --port 8000
npm --prefix src/ui run dev
```

Open http://localhost:5173.

## Docs

- Product: [docs/product/PRD.md](docs/product/PRD.md)
- Architecture: [docs/engineering/ARCHITECTURE.md](docs/engineering/ARCHITECTURE.md)
- Decisions: [docs/decisions/](docs/decisions/)
