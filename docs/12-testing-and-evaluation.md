# 12. Testing and Evaluation

## Test layers
- **Unit:** pure logic, provider adapters (`httpx.MockTransport`), Spotify client, tool wrappers, LangGraph guardrails (`tests/unit/`)
- **Contract:** opt-in live Spotify API checks (`tests/contract/test_spotify_live.py`, run with `pytest -m live`)
- **Golden commands:** 36 utterances -> expected tool calls, actions, forbidden tools, and reply checks (`tests/golden_commands/cases.json`, runner `scripts/run_golden.py`)
- **Integration (opt-in):** `--mode live` runs only safe read/refusal/unknown-song categories against real Spotify
- **Voice:** recorded audio samples and wake/false-trigger tests (Phase 5)
- **UI:** component tests (Phase 4)

## Golden command suite (Phase 2 — 36 cases)
Categories covered in `tests/golden_commands/cases.json`:
- Playback controls (`pause`, `resume`, `next`, `previous`, `shuffle_on`, `shuffle_off`)
- Volume (absolute and relative), now playing, queue read
- Search and play (track, album, artist, playlist)
- Ambiguous song (must ask clarifying question, must not call `play`)
- Unknown song (must not invent URI or claim playback started)
- Error scenarios: no active device, already paused, already playing, no previous track (`RestrictionViolatedError`), Premium required, rate limited, quota exceeded
- Queue add, like/unlike current track, playlist list/read, vague playlist removal (confirmation policy)
- Multi-step command (play playlist + enable shuffle)
- Typos and romanized Hindi/Marathi titles (`Tum Hi Ho`, `Zingaat from Sairat`)
- Non-music refusals (weather, coding)

## Acceptance target
- **Phase 2 target (owner-approved):** >= **85%** pass rate on the chosen local Ollama model with mocked Spotify.
- CI baseline (`FakeProvider` + mocked Spotify): **36/36 (100%)** via `tests/unit/test_golden_mock.py`.
- Local Ollama baseline (`2026-12-20`, see ADR-020 & `docs/evals/`):
  - `qwen3:4b`: **34/36 (94.44%)** Round 1 (**PASS** target); both failures (`search_play_artist`, `indic_marathi_zingaat`) fixed and verified in Round 2.
  - `qwen3:4b-instruct`: 29/36 (80.56%) LLM-only (`p50=731.2ms`, `p95=1453.9ms`; 4 hallucinated `play` replies).
  - `llama3.2:3b`: 22/36 (61.11%) LLM-only / 24/36 (66.67%) fast-path (`p50=634.7ms`).
  - `granite3.3:2b`: 4/36 (11.11%); `phi4-mini`: 2/36 (5.56%).

## Evaluation reports
- Saved as JSON under `docs/evals/` with date, mode, provider, model, pass rate, p50/p95 latency, failure categories, and per-case outcomes.

## CI checks
- `ruff check .` and `ruff format --check .`
- `mypy` (`strict = true`)
- `pytest` (excludes `@pytest.mark.live` by default)
- Pre-commit secret scanner (`scripts/check_secrets.py`)
