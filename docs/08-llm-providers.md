# 08. LLM Providers

## Provider interface (contract)
- Accepts: messages, tool schemas, generation settings
- Returns: assistant text and/or tool calls in one normalized format
- Capabilities flags: supports tool calling, streaming, structured output, max context
- Errors normalized: auth, rate limit, timeout, model unavailable, malformed tool call

## Adapters
- Ollama (default, local)
- OpenAI
- Gemini
- Claude
- Each adapter lives in src/providers and contains all provider-specific formatting

## Ollama sizing for the owner's laptop (6 GB VRAM, 16 GB RAM)
- Choose a model that supports tool calling
- 7-8B class at 4-bit quantization is the practical ceiling for the GPU; 3-4B models are the fallback if latency or VRAM is a problem
- Model choice is made from the current Ollama library at the start of Phase 2 and recorded in the decisions log
- Small local models are less reliable at tool calling: keep tool schemas simple, fewer tools per turn, and measure with the golden suite

## Settings
- Active provider and model
- API key per provider (stored securely, never logged)
- Timeout, temperature (low by default for tool use)
- "Fallback provider" option (for example local first, cloud if local fails): optional

## Switching semantics
- Switch applies to the next turn
- In-flight turn finishes with the old provider
- Memory unaffected (docs/07)
- If the selected provider lacks tool calling, show a warning and block selection for agent use

## Costs and quotas
- Local model: free, uses GPU
- Cloud providers: user's own keys and billing
- The owner has a Google AI Plus plan; **VERIFY** whether it includes any Gemini API usage (consumer subscriptions are generally billed separately from API usage) and check Google AI Studio free-tier limits before relying on them

## Testing
- Same golden suite runs against each adapter; results tracked in a comparison table in the repo
