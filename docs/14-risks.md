# 14. Risk Register

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Spotify tightens or changes API/Development Mode rules again | High | High | Single Spotify module; re-verify docs each phase; keep features degradable |
| R2 | Premium lapse disables Development Mode app | Medium | High | Clear error message; document requirement |
| R3 | Local model unreliable at tool calling | Medium | High | Simple schemas, fewer tools, golden suite, fallback to cloud provider |
| R4 | Music drowns out the wake word/commands | High | Medium | Volume ducking, headphones guidance, push-to-talk fallback |
| R5 | Latency too high on laptop (STT + LLM + TTS) | Medium | Medium | Small STT model on CPU, tune prompts, measure per stage |
| R6 | 6 GB VRAM exhausted | Medium | Medium | Place STT on CPU; use smaller LLM |
| R7 | Python backend packaging with Tauri is painful | Medium | Medium | Build browser version first; Electron as fallback |
| R8 | Search misses Hindi/Marathi titles | Medium | Medium | Multi-query strategy, artist+title, show choices when unsure |
| R9 | Wake word engine does not support the desired custom phrase easily | Medium | Medium | Evaluate engines in Phase 5; allow a few preset phrases |
| R10 | Spotify developer terms restrict some AI usage | Low-Medium | High | Review terms (VERIFY); inference-time use only; no model training on Spotify data |
| R11 | Scope creep (more apps, features) | High | Medium | Keep v1 scope doc authoritative; park ideas in v2 list |
| R12 | Secrets leak in open-source repo | Low | High | Git-ignore, secret scanning, credential store |
| R13 | Cloud providers change APIs | Medium | Low | Adapters isolate changes; pinned versions |
