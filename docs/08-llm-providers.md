# 08. LLM Providers

## Provider interface (contract, ADR-018)
- `LLMProvider` protocol in `src/providers/base.py`
- Accepts: normalized `Message` sequence, `ToolDefinition` schemas, `GenerationConfig` (`temperature`, `num_ctx`, `timeout_seconds`, `max_tokens`, `think`)
- Returns: `ChatResponse` (`content`, `tool_calls`, `model`, `latency_ms`, token counts)
- Capabilities flags: `supports_tool_calling`, `supports_streaming`, `supports_structured_output`, `max_context_tokens`
- Normalized errors (`src/providers/errors.py`): `ProviderUnavailableError`, `ModelNotFoundError`, `ProviderTimeoutError`, `ProviderRateLimitError`, `ProviderAuthError`, `MalformedToolCallError`

## Adapters
- `FakeProvider` (`src/providers/fake.py`): deterministic scripted provider for unit tests and CI golden runs
- `OllamaProvider` (`src/providers/ollama.py`): local REST adapter via `httpx` (`/api/tags`, `/api/chat` with `stream: false` and OpenAI-compatible `tools` schema)
- Cloud adapters (OpenAI, Gemini, Claude) deferred to Phase 6

## Ollama sizing & shortlist (6 GB VRAM, 16 GB RAM, RTX 4050 Laptop)
Verified against `ollama.com/library` cards on 2026-12-20. No model is selected yet; final choice follows the live golden suite comparison (ADR-020):

| Model Tag | Download Size | Tool Calling | License | Expected VRAM w/ ctx | Role |
|---|---|---|---|---|---|
| `qwen3:4b` | ~2.5-3.0 GB | Yes (toggleable thinking) | Apache-2.0 | ~4-5 GB | Strongest quality candidate |
| `phi4-mini` | ~2.5 GB (3.8B) | Yes | MIT | ~3.5-4.5 GB | Compact reasoning candidate |
| `llama3.2:3b` | ~2.0 GB | Yes | Llama 3.2 License | ~3-4 GB | Fast lightweight fallback |
| `granite3.3:2b` | ~1.5 GB | Yes | Apache-2.0 | ~2.5-3 GB | Maximum VRAM headroom |

*(Excluded `qwen2.5:3b` due to its non-commercial Qwen Research License.)*

## Settings
- Active provider and model (`OLLAMA_HOST` default `http://127.0.0.1:11434`)
- Context size (`num_ctx=4096` default to leave VRAM headroom for Spotify and future voice pipeline)
- Timeout (`60s` default), temperature (`0.1` default for tool calling)

## Switching semantics
- Switch applies to the next turn
- Memory is completely independent of provider format (ADR-007, docs/07)

## Testing
- Same golden suite (`scripts/run_golden.py`) runs against every shortlisted model; reports saved in `docs/evals/`.
