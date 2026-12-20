# 03. Architecture

## High-level components
- **Desktop shell (Tauri, late phase):** window, tray, auto-start; hosts the UI
- **UI (React):** chat, now playing, playlists, settings; talks to the local server
- **Local server (FastAPI):** HTTP for commands/settings, WebSocket for live events (playback state, agent progress, voice status)
- **Agent core (LangGraph-style):** intent understanding, tool calling, policies, confirmation flow
- **Tool layer:** typed tools the agent can call (see engineering/tool-interface-spec.md)
- **Spotify module:** the only code that talks to Spotify (auth, devices, playback, library, playlists, taste data)
- **Voice service:** wake word, voice activity detection, speech-to-text, text-to-speech, volume ducking
- **Memory service:** SQLite plus vector index; preferences, history, taste profile, semantic recall
- **Provider layer:** one interface, adapters for Ollama, OpenAI, Gemini, Claude

## Diagram (text)
```
[Mic] -> Voice service (wake word -> VAD -> STT) -+
[UI text/chat] -----------------------------------+-> Local server -> Agent core -> Tool layer -> Spotify module -> Spotify
                                                                   |       |  
                                                                   |       +-> Memory service (SQLite + vectors)
                                                                   +-> Provider layer -> Ollama / OpenAI / Gemini / Claude
Agent reply -> UI (text) and Voice service (TTS -> speakers)
Spotify state (polling/events) -> Local server -> UI via WebSocket
```

## Process model
- v1 dev: one Python process (FastAPI + agent + voice worker threads) plus the React dev server
- Voice runs in its own worker (thread or subprocess) so audio never blocks the API
- Packaged: Tauri launches the Python backend as a bundled sidecar and the UI as its window
- Backend is the single source of truth; UI is a thin client

## Core data flows
### A. Text command ("play Kesariya")
- UI sends text to server, server passes to agent with memory context
- Agent chooses `search_music` then `play`
- Spotify module executes against the active device
- Result goes back to the agent, which writes a short reply
- Reply shown in UI (and spoken if voice replies are on); command and outcome logged to memory

### B. Voice command
- Wake word detected: voice service lowers Spotify volume (ducking), starts listening
- VAD marks end of speech; STT transcribes locally
- Same path as flow A from the transcript onward
- After the reply, volume is restored; TTS speaks the reply (ducking applied during speech if music is playing)

### C. Playlist generation
- Agent confirms size (asks if missing) and checks the new-songs setting
- Fetches taste summary from memory/Spotify
- LLM proposes candidate songs/artists
- Each candidate resolved via Spotify search; mismatches and duplicates dropped
- Approval step if the agent initiated the idea and auto-create is off
- Playlist created and tracks added; summary reply with count and any dropped items

### D. Model switch
- Settings change selects a new provider/model; the provider layer swaps adapters
- Memory is untouched: stored as plain text/structured data and a fixed local embedding model

## Failure handling
- No active device: ask the user to open Spotify or choose a device; optionally offer to start playback on the desktop app
- Premium lapsed or API denied: explain clearly, stop retrying
- Rate limit (429): honor retry-after, back off, tell the user if the delay is noticeable
- Model failure/timeout: retry once, then report; suggest switching provider
- STT empty/low confidence: ask the user to repeat
- Network loss: playback control fails gracefully; local features (memory, settings) keep working

## Extensibility
- Music service adapters: tools call a service interface, so a second service could be added later without changing the agent
- Clients: any client that speaks the local API (future Pi/phone) can reuse the backend logic
- Providers: new adapter implements the provider interface only
