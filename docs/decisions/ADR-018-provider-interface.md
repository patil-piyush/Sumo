# ADR-018: Provider-neutral chat and tool-calling interface

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- ADR-008 requires pluggable LLM providers with local Ollama as the Phase 2 default and cloud providers (OpenAI, Gemini, Claude) arriving in Phase 6.
- Agent logic and memory must not depend on any provider SDK or message format.

## Decision
- Define a minimal `LLMProvider` `Protocol` in `src/providers/base.py` using immutable Pydantic models (`Message`, `ToolCall`, `ToolDefinition`, `ChatResponse`, `GenerationConfig`, `ProviderCapabilities`) and normalized errors (`ProviderError` subclasses).
- Implement `FakeProvider` for deterministic offline testing and `OllamaProvider` over `httpx` (ADR-016) targeting Ollama's documented REST endpoints (`GET /api/tags`, `POST /api/chat` with OpenAI-compatible `tools` schema, `stream: false`, `options.num_ctx`).
- Sources verified on 2026-12-20: Ollama API documentation (`https://ollama.com/blog/tool-support`, `docs/api.md` on `ollama.com`).

## Alternatives considered
- **LangChain chat model wrappers (`langchain-ollama`, etc.):** Adds heavy provider-specific dependency churn and leaks LangChain message classes into core state and memory.
- **Custom minimal `LLMProvider` protocol (chosen):** Tiny surface area, strict typing, trivial to fake, zero lock-in.

## Reasons
- Keeps `src/agent/` and `src/memory/` completely decoupled from provider SDKs.
- Supports exact deterministic testing via `FakeProvider` and `httpx.MockTransport`.
- Maps cleanly to Ollama now and cloud REST/SDK adapters in Phase 6.

## Consequences and trade-offs
- Each Phase 6 cloud adapter writes a small translation layer between provider wire format and `Message`/`ChatResponse`.
- Streaming is represented as a capability flag (`supports_streaming=False` for Phase 2) and can be added later without changing non-streaming callers.

## Revisit when
- Streaming token output is needed in Phase 4/5 UI or voice TTS.
