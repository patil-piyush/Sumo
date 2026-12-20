# Repo Structure

```
Sumo/
  README.md
  docs/                 planning, design, decisions
  engineering/          technical specs (this folder)
  src/
    spotify/            only code that talks to Spotify
    agent/              graph, policies, prompts, tool wiring
    providers/          LLM provider interface and adapters
    voice/              wake word, VAD, STT, TTS, ducking
    memory/             SQLite access, taste profile, embeddings, retrieval
    api/                local server (HTTP + WebSocket)
  ui/                   React frontend
  tests/
    unit/
    contract/           Spotify and provider fixtures/mocks
    golden_commands/    utterance -> expected tool calls (data files)
    voice/              recorded audio samples and tests
  config/               example config
  scripts/              helper scripts
```

## Dependency direction (strict)
- ui -> api -> agent -> (spotify, memory, providers)
- voice -> api/agent entry points only
- spotify, memory, providers never import agent or api
- Prevents tangled code and keeps modules testable

## Naming and boundaries
- Each src folder has a README stating responsibility, public interface, and what it must not do
- Cross-module contracts are typed models, not raw dictionaries
