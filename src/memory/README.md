# memory
- Responsibility: provider-independent SQLite memory (`settings`, `preferences`, `command_log`, `conversations`, `messages`, `taste_snapshots`, `playlists_created`, `memory_notes`, `embeddings_meta`, `sqlite-vec` `memory_vectors`), taste profile builder, local embedding adapter, and token-budgeted retrieval policy
- Public interface: `open_database`, `MemoryService`, `TasteProfileBuilder`, `SqliteVecStore`, `MemoryRetriever`, `OllamaEmbeddingProvider`, `FakeEmbeddingProvider`, and typed models
- Must not: import `agent`, `api`, or `voice`; store secrets/tokens or provider-specific message blobs
- See: `docs/07-memory-design.md`, `engineering/data-model.md`, ADR-007, ADR-021, ADR-022
