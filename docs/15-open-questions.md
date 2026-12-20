# 15. Open Questions

| # | Question | Needed by | Notes |
|---|---|---|---|
| Q1 | Project name | Phase 0 | "Music Agent" is a working title |
| Q2 | License: MIT or Apache-2.0 | Phase 0 | Apache-2.0 adds a patent grant; MIT is simpler |
| Q3 | Custom wake phrase and engine (openWakeWord vs Porcupine) | Phase 5 | Check custom phrase support and licensing |
| Q4 | Which Ollama model | Phase 2 | Depends on tool-calling quality within 6 GB VRAM |
| Q5 | Vector index: sqlite-vec or Chroma | Phase 3 | Prefer fewer dependencies |
| Q6 | Embedding model choice | Phase 3 | Must be local and fixed |
| Q7 | TTS engine and default voice | Phase 5 | Quality vs latency |
| Q8 | Is Spotify's current search limit enough for the candidate-resolution step | Phase 1 | VERIFY |
| Q9 | Which taste endpoints remain available in Development Mode | Phase 1 | VERIFY |
| Q10 | Redirect URI format Spotify currently accepts | Phase 0 | VERIFY |
| Q11 | Local session token between UI and backend: required or optional | Phase 4 | Recommended |
| Q12 | Autonomous shuffle: separate setting or part of auto-actions | Phase 2 | Currently listed as a setting |
| Q13 | Memory retention windows | Phase 3 | Defaults to be set and exposed |
| Q14 | Google AI Plus: any API benefit | Phase 6 | VERIFY on Google's pages |
