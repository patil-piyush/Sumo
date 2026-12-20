# ADR-008: Pluggable LLM providers with Ollama as default

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The owner wants OpenAI, Gemini, Claude and an offline model, switchable dynamically, with memory unaffected by the switch.

## Decision
- One provider interface with adapters; Ollama (local) is the default; API providers are placeholders in settings until implemented in Phase 6.

## Alternatives considered
- Single provider
- Provider interface with adapters

## Reasons
- Avoids lock-in and cost surprises
- Local model respects privacy and works offline
- Provider-independent memory (ADR-007) makes switching safe

## Consequences and trade-offs
- More code and testing (golden suite per provider)
- Behavior differs between models, especially small local ones

## Revisit when
- A provider's API changes or the local model proves too unreliable for tool calling
