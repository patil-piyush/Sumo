# ADR-020: Local Ollama model choice (provisional primary: `qwen3:4b`)

- **Date:** 2026-12-20
- **Status:** Accepted (owner — provisional primary)

## Context
- Target hardware: Intel i5-13450HX, 16 GB RAM, NVIDIA RTX 4050 Laptop GPU (6 GB VRAM), ~83 GB free disk.
- Acceptance target for Phase 2: **>= 85%** pass rate on the 36-case golden suite (mocked Spotify), leaving VRAM headroom for the Spotify desktop app and future Phase 5 voice pipeline.
- Owner latency goal: median **< ~3 s** for simple commands, with warm and cold numbers recorded.

## Decision
- Set **`qwen3:4b`** (Apache-2.0, `Q4_K_M`, ~2.5 GB, 3.2 GB VRAM at `num_ctx=4096`, 100% GPU) as the **provisional primary** local Ollama model because it is the only tested local model that clears the **>= 85%** gate without hallucinating unconfirmed playback actions.
- Enable the **deterministic fast path** (`src/agent/fast_path.py`) by default for unambiguous simple commands (`pause`, `resume`/`play` with no target, `next`, `previous`, shuffle toggles, exact numeric volume) so simple commands bypass the LLM entirely (**0.1–0.2 ms** local dispatch).
- Set **`keep_alive="10m"`** and compact tool JSON schemas (`-22%` tool-schema characters: 6,932 → 5,427) in `OllamaProvider` / `tools.py`.
- Record **`qwen3:4b-instruct`** (non-thinking, ~2.5 GB, Apache-2.0) as a fast-latency candidate to revisit only after adding a code-level `play`-after-search guardrail (it scored 80.56% due to claiming `"Playing..."` without calling `play`).
- Keep **`llama3.2:3b`** as a lightweight fast fallback note (lower accuracy, sub-second warm latency).

## Evaluation results (36-case golden suite, mocked Spotify, 2026-12-20)
| Model | Mode | Pass Rate | p50 | p95 | Key Observation |
|---|---|---|---|---|---|
| **`qwen3:4b`** (Round 1) | LLM-only | **34/36 (94.44%)** | 14,731 ms | 47,533 ms | Thinking enabled by default; failed only `search_play_artist` and `indic_marathi_zingaat` (both fixed in Round 2) |
| `qwen3:4b-instruct` (Round 2) | LLM-only | 29/36 (80.56%) | **731 ms** | **1,454 ms** | ~20x faster, **but below 85%**: claimed `"Playing..."` 4 times without calling `play` and missed `like_track`/`unlike_track` |
| `llama3.2:3b` (Round 1) | LLM-only | 21/36 (58.33%) | 848 ms | 1,655 ms | Fast, weak multi-step tool chaining |
| `llama3.2:3b` (Round 2) | LLM-only | 22/36 (61.11%) | 743 ms | 1,015 ms | Fails `search->play` chaining & calls tools on non-music queries |
| `llama3.2:3b` (Round 2) | Fast path | 24/36 (66.67%) | **635 ms** | **966 ms** | Simple commands drop to 0.1–0.4 ms local dispatch |
| `granite3.3:2b` (Round 1) | LLM-only | 4/36 (11.11%) | 305 ms | 1,615 ms | Template skips tool instructions when custom system prompt is set |
| `phi4-mini` (Round 1) | LLM-only | 2/36 (5.56%) | 553 ms | 9,272 ms | Emits raw JSON text without `<\|tool_call\|>` tag; parser returns `tool_calls=None` |

## Latency pass findings (warm vs cold)
- **`qwen3:4b`** (`ollama stop` before first call, `num_ctx=4096`, 100% GPU, ~52 tok/s):
  - Cold LLM-only (`pause`): **11,482 ms**
  - Warm LLM-only (`pause`): **9,594 ms** (raw `/api/chat`: `load=16 ms`, `prompt_eval=2,178 tok / 26 ms` KV-cache hit, **`eval=293 tok / 5,677 ms`**)
  - Fast path (`pause`, `resume`, `next`, `volume 35`): **0.1–0.2 ms** local dispatch (+ Spotify API round-trip live)
- **`qwen3:4b-instruct`** (`ollama stop` before first call, `num_ctx=4096`, 100% GPU):
  - Cold LLM-only (`pause`): **3,830 ms**
  - Warm LLM-only (`pause`/`resume`/`next`/`previous`): **512–588 ms**
  - Multi-step warm (`search_music -> play`): **1,216–1,385 ms**
- **Fixed Round 2 cases (`qwen3:4b`, warm LLM-only):**
  - `search_play_artist` ("Play some Arijit Singh"): **PASS** (27,198 ms) — policy now directs `type="artist"`
  - `indic_marathi_zingaat` ("Play Zingaat from Sairat"): **PASS** (42,277 ms) — `artist_hint` now matches `album.name` as well as artist names
- **Root cause for `qwen3:4b`:** Ollama's `qwen3:4b` tag has `thinking default=true` baked into its Go template (`<think>\n` injected unconditionally). Even `"think": false`, `/no_think`, and pre-closing `<think>\n\n</think>\n\n` still produced 150–664 thinking tokens per call. Non-thinking `qwen3:4b-instruct` confirms removing thinking drops warm latency **20x** (14.7 s → 0.73 s), at the cost of lower tool-chaining discipline without a guardrail.

## Round 2 template & larger-model checks (`2026-12-20`)
- **`granite3.3:2b` retest (with official `<|tool_call|>` prompt appended):** returned `eval=3`, empty content, `tool_calls=None` — not viable without a custom parser.
- **`phi4-mini` retest (with explicit `<|tool_call|>` hint):** returned bare JSON `[{"name":"playback_control",...}]` without `<|tool_call|>` tags, so Ollama returned `tool_calls=None`.
- **Larger models checked on `ollama.com/library` (partly fit in 6 GB VRAM):**
  - `qwen3:8b` (~5.2 GB `Q4_K_M`, Apache-2.0, native tools + thinking) — partial RAM offload at `num_ctx=4096`; slower.
  - `llama3.1:8b` (~4.7–4.9 GB `Q4_K_M`, Llama 3.1 Community License, native tools, non-thinking) — tight fit in 6 GB VRAM; strong alternative to evaluate in Phase 6 comparisons.
  - `mistral:7b` v0.3 (~4.4 GB, Apache-2.0, native tools).

## Consequences and trade-offs
- Simple playback commands hit well under 3 s immediately via the deterministic fast path.
- Complex multi-step commands are accurate (**34/36 R1; both R1 failures fixed**) on `qwen3:4b`, with truthful tool confirmation, at higher latency on multi-step turns.
- `_strip_thinking_tags` in `src/providers/ollama.py` cleans leaked `<think>...</think>` and stray `</think>` blocks from hybrid models.

## Revisit when
- Evaluating a truth/confirmation verifier node so `qwen3:4b-instruct` (0.73 s median) can safely clear **>= 85%**.
- Phase 6 compares cloud providers (OpenAI, Gemini, Claude) and optional 7–8B local models on the same suite.
