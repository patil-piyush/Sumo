# 08. LLM Providers

## Provider interface (contract, ADR-018)
- `LLMProvider` protocol in `src/providers/base.py`
- Accepts: normalized `Message` sequence, `ToolDefinition` schemas, `GenerationConfig` (`temperature`, `num_ctx`, `timeout_seconds`, `max_tokens`, `think`)
- Returns: `ChatResponse` (`content`, `tool_calls`, `model`, `latency_ms`, token counts)
- Capabilities flags: `supports_tool_calling`, `supports_streaming`, `supports_structured_output`, `max_context_tokens`
- Normalized errors (`src/providers/errors.py`): `ProviderUnavailableError`, `ModelNotFoundError`, `ProviderTimeoutError`, `ProviderRateLimitError`, `ProviderAuthError`, `MalformedToolCallError`

## Adapters
- `FakeProvider` (`src/providers/fake.py`): deterministic scripted provider for unit tests and CI golden runs
- `OllamaProvider` (`src/providers/ollama.py`): local REST adapter via `httpx` (`/api/tags`, `/api/chat` with `stream: false`, `keep_alive="10m"`, thinking-tag stripping, and OpenAI-compatible `tools` schema)
- Cloud adapters (OpenAI, Gemini, Claude) deferred to Phase 6

## Ollama model evaluation & choice (6 GB VRAM, 16 GB RAM, RTX 4050 Laptop)
Verified against `ollama.com/library` and benchmarked on 2026-12-20 (full details in **ADR-020**):

| Model Tag | Size | License | Pass Rate (36 cases) | p50 / p95 | Status |
|---|---|---|---|---|---|
| **`qwen3:4b`** | ~2.5 GB | Apache-2.0 | **34/36 (94.44%)** R1; both R1 failures fixed in R2 | 14.7s / 47.5s (thinking default=true) | **Provisional primary** (ADR-020) |
| `qwen3:4b-instruct` | ~2.5 GB | Apache-2.0 | 29/36 (80.56%) | **731 ms / 1,454 ms** (warm simple: 512–588 ms) | Fast candidate; missed `play` calls 4x (needs guardrail) |
| `llama3.2:3b` | ~2.0 GB | Llama 3.2 License | 22/36 (61.1%) LLM-only; 24/36 (66.7%) fast-path | 743 ms / 1,015 ms (635 ms w/ FP) | Fast fallback candidate |
| `granite3.3:2b` | ~1.5 GB | Apache-2.0 | 4/36 (11.1%) | 305 ms / 1,615 ms | Rejected (template/parser issue) |
| `phi4-mini` | ~2.5 GB | MIT | 2/36 (5.6%) | 553 ms / 9,272 ms | Rejected (raw JSON, no tool tag) |

- **Latency root cause:** `qwen3:4b` forces thinking tokens even when `think: false` or `/no_think` is set; prompt eval is ~26 ms (KV cached) and model load is ~16 ms warm. `qwen3:4b-instruct` proves non-thinking drops warm median **20x** (14.7 s → 0.73 s), though it needs a guardrail before replacing `qwen3:4b`.
- **Simple commands:** bypassed via `src/agent/fast_path.py` (0.1–0.2 ms local dispatch).
- **Optional larger models checked (partial RAM offload in 6 GB VRAM):** `qwen3:8b` (~5.2 GB, Apache-2.0), `llama3.1:8b` (~4.7–4.9 GB, Llama 3.1 License), `mistral:7b` v0.3 (~4.4 GB, Apache-2.0).
- *(Excluded `qwen2.5:3b` due to its non-commercial Qwen Research License.)*

## Settings
- Active provider and model (`OLLAMA_HOST` default `http://127.0.0.1:11434`)
- Context size (`num_ctx=4096` default to leave VRAM headroom for Spotify and future voice pipeline)
- Keep-alive (`10m` default), timeout (`60s` default), temperature (`0.1` default for tool calling)

## Switching semantics
- Switch applies to the next turn
- Memory is completely independent of provider format (ADR-007, docs/07)

## Testing
- Same golden suite (`scripts/run_golden.py`) runs against every model; reports saved in `docs/evals/`.
