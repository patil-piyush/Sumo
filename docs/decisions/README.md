# Decision Log

One file per decision. Status values:
- **Accepted (owner):** decided by the project owner
- **Accepted (delegated):** recommended by Claude at the owner's request and adopted; revisit if evidence disagrees
- **Proposed:** not yet decided
- **Superseded:** replaced by a later decision (link it)

## Index
| ADR | Title | Status |
|---|---|---|
| 001 | Spotify only | Accepted (owner) |
| 002 | Laptop first, other devices later | Accepted (owner) |
| 003 | Control playback via Spotify Connect, not an in-app player | Accepted (delegated) |
| 004 | Python for agent and backend | Accepted (owner) |
| 005 | Voice pipeline runs in Python, not the browser | Accepted (delegated) |
| 006 | Tauri as desktop shell (browser UI first) | Accepted (delegated) |
| 007 | SQLite plus vector index for memory; no Neo4j or MongoDB | Accepted (delegated) |
| 008 | Pluggable LLM providers with Ollama default | Accepted (owner) |
| 009 | PKCE and bring-your-own Spotify client ID | Accepted (delegated) |
| 010 | Playlist confirmation policy | Accepted (owner) |
| 011 | LangGraph-style agent framework | Accepted (owner goal; framework delegated) |
| 012 | New-songs discovery default and toggle | Accepted (owner) |
| 013 | English voice first, multilingual later | Accepted (owner) |
| 014 | License choice (MIT) | Accepted (owner) |
| 015 | Open source with no multi-user accounts | Accepted (owner) |
| 016 | HTTP client library (httpx) | Accepted (delegated) |
| 017 | Token storage (keyring / OS credential store) | Accepted (delegated) |
| 018 | Provider-neutral chat and tool-calling interface | Accepted (delegated) |
| 019 | LangGraph agent loop implementation | Accepted (delegated) |
| 020 | Local Ollama model choice (provisional: qwen3:4b) | Accepted (owner) |
| 021 | Fixed local embedding model (nomic-embed-text) | Accepted (delegated) |
| 022 | Vector index (sqlite-vec in single-file SQLite) | Accepted (delegated) |

## Template
- Title, Date, Status
- Context
- Decision
- Alternatives considered
- Reasons
- Consequences and trade-offs
- Revisit when
