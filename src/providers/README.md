# providers
- Responsibility: provider-neutral chat/tool-calling interface, normalized errors, `FakeProvider`, and local `OllamaProvider` adapter (ADR-008)
- Public interface: `LLMProvider`, `OllamaProvider`, `FakeProvider`, `Message`, `ToolCall`, `ToolDefinition`, `ChatResponse`, `GenerationConfig`, `ProviderCapabilities`, `ProviderError` subclasses
- Must not: import `agent`, `api`, `memory`, `spotify`, or `voice`; contain prompt or agent policy logic
- See: `docs/08-llm-providers.md`, ADR-008, ADR-018
