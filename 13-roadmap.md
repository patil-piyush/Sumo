# 13. Roadmap

Sizes: S = a few days, M = 1-2 weeks, L = 2+ weeks (rough, part-time). No fixed deadline; quality over speed.
Rule: do not start a phase until the previous phase's acceptance criteria pass.

## Phase 0: Foundations (S)
- [ ] Repo created, structure from engineering/repo-structure.md
- [ ] License chosen (ADR-014)
- [ ] Spotify developer app created under the Premium account
- [ ] Config system, `.env.example`, secrets git-ignored
- [ ] README skeleton, decisions log in place
- [ ] Confirm Spotify redirect URI rules (**VERIFY**)
- Acceptance: fresh clone plus documented steps reaches a hello script; no secrets in git history

## Phase 1: Spotify control layer (M)
- [ ] OAuth PKCE login, token storage, automatic refresh
- [ ] Device discovery and clear no-device error
- [ ] Typed wrapper: search, play, pause, resume, next, previous, volume, shuffle
- [ ] Queue add, like/save, playlist list/create/add/remove/read, top items, recently played
- [ ] Verify current endpoint availability and limits (**VERIFY** list in docs/04)
- [ ] Error taxonomy and rate-limit handling
- Acceptance: a CLI script exercises every capability on the owner's account; premium-lapse and no-device errors are readable
- Review gate: share the wrapper's function list for interface review

## Phase 2: Agent core, text only (L)
- [ ] Provider interface plus Ollama adapter; pick the Ollama model (record in decisions)
- [ ] Tool definitions per engineering/tool-interface-spec.md
- [ ] LangGraph-style loop with behavior rules and confirmation policy
- [ ] Golden command suite (30-40 cases) and runner
- Acceptance: agreed pass rate on the local model; failures categorized; unknown-song, wrong-device and API-failure cases handled gracefully

## Phase 3: Memory and playlist generation (L)
- [ ] SQLite schema, memory service, settings store
- [ ] Command log, preferences, taste profile builder
- [ ] Fixed embedding model and vector index; retrieval policy
- [ ] Playlist pipeline (size rule, new-songs toggle, resolve, dedupe, approval rules)
- Acceptance: sample prompts produce playlists with at least 80% valid tracks; memory persists across restarts; memory works unchanged after swapping the model

## Phase 4: Local server and UI (L)
- [ ] FastAPI endpoints and WebSocket events per engineering/api-contracts.md
- [ ] React UI: chat, now playing, playlist view, settings
- [ ] Approval cards for agent-proposed actions
- Acceptance: all Phase 2-3 features usable from the UI; playback changes made in Spotify appear in the UI within a few seconds

## Phase 5: Voice (L, highest risk)
- [ ] Push-to-talk path: mic, STT, agent, TTS
- [ ] Wake word and VAD
- [ ] Volume ducking and restore
- [ ] Barge-in/interrupt handling
- [ ] Latency measurements recorded
- Acceptance: wake word works with moderate music; false triggers acceptable over an hour of ambient audio; end-to-end latency documented

## Phase 6: Multi-provider and settings polish (M)
- [ ] OpenAI, Gemini, Claude adapters
- [ ] Runtime switching, secure key storage
- [ ] Provider comparison results from the golden suite
- Acceptance: suite runs on every provider; switching mid-session keeps memory

## Phase 7: Desktop packaging (M)
- [ ] Tauri shell, Python backend as sidecar
- [ ] Tray, start on login, background listening
- Acceptance: installer works on a clean Windows machine without a terminal

## Phase 8: Open-source release (S-M)
- [ ] README with Spotify app setup and Premium requirement
- [ ] Architecture diagram, demo video, contributing guide, issue templates
- [ ] v2 roadmap published
- Acceptance: a friend follows the README cold and succeeds; CI green

## After v1 (v2 candidates)
- Hindi/Marathi voice with larger speech models
- Raspberry Pi client, phone client
- Optional in-app player (Web Playback SDK)
- Additional music services if official APIs exist
- Lyrics, podcasts, audiobooks, sharing
