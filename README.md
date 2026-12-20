# Sumo

An open-source, voice-controlled AI agent for Spotify: "Alexa, but only for music."

- **Status:** Phase 0–2 complete (`phase-2-complete`); Phase 3 built & awaiting live playlist eval & review gate (as of 2026-12-20)
- **Owner:** Piyush Patil
- **License:** MIT (see [LICENSE](LICENSE) and ADR-014)
- **Platform (v1):** Windows laptop, desktop app. Raspberry Pi and phone later.

## What it does (v1)
- Plays songs, artists, albums and your playlists by voice or text
- Pause, resume, skip, previous, volume, shuffle, queue
- Creates playlists from a mood/prompt or from your listening taste
- Adds/removes songs in your playlists, likes songs
- Wakes on a custom phrase and talks back
- Works with a local model (Ollama) or cloud models (OpenAI, Gemini, Claude), switchable at runtime
- Remembers your preferences and taste across sessions, independent of the model in use

## Documentation map
| Doc | Purpose |
|---|---|
| docs/00-project-overview.md | Vision, goals, non-goals, success criteria |
| docs/01-scope-v1.md | Exact v1 scope, settings, out-of-scope, future scope |
| docs/02-requirements.md | Functional and non-functional requirements with IDs |
| docs/03-architecture.md | Components, data flows, process model |
| docs/04-spotify-integration.md | Spotify constraints, auth, capability matrix, verification checklist |
| docs/05-agent-design.md | Agent behavior, tools, policies, confirmation rules |
| docs/06-voice-pipeline.md | Wake word, VAD, STT, TTS, echo problem |
| docs/07-memory-design.md | Memory layers, taste profile, provider independence |
| docs/08-llm-providers.md | Provider interface, Ollama sizing, switching |
| docs/09-ui-design.md | Screens, states, visual direction |
| docs/10-hardware-and-performance.md | Laptop budget, latency targets |
| docs/11-security-and-privacy.md | Secrets, local server, mic, Spotify policy notes |
| docs/12-testing-and-evaluation.md | Test layers, golden command suite, metrics |
| docs/13-roadmap.md | Phased plan with acceptance criteria |
| docs/14-risks.md | Risk register |
| docs/15-open-questions.md | Undecided items |
| docs/16-glossary.md | Terms |
| docs/decisions/ | One file per decision (ADR) with reasons |
| engineering/ | Repo layout, tool spec, API contracts, data model, config, dev setup, standards |

## Folder layout
- docs/ : all planning and design documents
- engineering/ : technical specifications used while building
- src/ : implementation (`config.py`, `spotify/` in Phase 1; other folders remain skeletons)
- ui/ : React frontend (empty skeleton)
- tests/ : test layers (`unit/`, `contract/`, `golden_commands/`, `voice/`)
- config/ : example configuration
- scripts/ : helper scripts (`hello.py`, `check_secrets.py`, `spotify_cli.py`)

## Quick start (Phase 0, Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
pre-commit install
Copy-Item .env.example .env
# Edit .env and set SPOTIFY_CLIENT_ID (keep SPOTIFY_REDIRECT_URI=http://127.0.0.1:8765/callback)
python scripts/hello.py
```

See [engineering/dev-setup.md](engineering/dev-setup.md) for Spotify Developer Dashboard setup instructions.

## Conventions
- Items marked **VERIFY** depend on Spotify or third-party behavior that changes often; re-check at the start of each phase.
- Decisions marked "Accepted (owner)" were made by the project owner. "Accepted (delegated)" were recommended by Claude at the owner's request and adopted; revisit if evidence disagrees.
