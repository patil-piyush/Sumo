# ADR-021: Fixed local embedding model (`nomic-embed-text`)

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- ADR-007 and `docs/07-memory-design.md` require **one fixed local embedding model** so semantic memory survives switching chat LLM providers (Ollama, OpenAI, Gemini, Claude).
- Target hardware: 6 GB VRAM, 16 GB RAM, ~83 GB free disk.

## Decision
- Use **`nomic-embed-text`** (v1.5, **768 dimensions**, ~274 MB F16 download, **Apache-2.0** license) via Ollama's `POST /api/embed` endpoint (verified on `ollama.com` on 2026-12-20).
- Record `embedding_model_id` and `dimensions` alongside every vector in `embeddings_meta` so model changes are detected explicitly.
- **Migration path if the embedding model ever changes:**
  1. Update `EMBEDDING_MODEL_ID` and `EMBEDDING_DIMENSIONS` in config/code and write a superseding ADR.
  2. Run `SqliteVecStore.needs_reembed(model_id)` — it detects mismatched rows in `embeddings_meta`.
  3. Rebuild the `memory_vectors` `vec0` table from the plain-text `memory_notes` table via `reembed_all(provider)` without losing any text notes, preferences, command log, or taste snapshots.

## Alternatives considered
- **`nomic-embed-text` (chosen):** Strong retrieval quality, 768 dims, ~274 MB, Apache-2.0, runs locally in Ollama with zero extra Python ML stack (`torch`/`sentence-transformers`).
- **`all-minilm` (`l6-v2`):** Smaller (~46 MB, 384 dims, Apache-2.0) but weaker on longer/mixed-language descriptions.
- **`mxbai-embed-large`:** Larger (~670 MB, 1024 dims, Apache-2.0); more VRAM overhead when co-resident with chat/voice models.
- **`sentence-transformers`:** Pulls PyTorch (~2+ GB) and complicates desktop packaging (Phase 7).

## Reasons
- Reuses Ollama (already installed), Apache-2.0 license, minimal VRAM/disk footprint, good semantic quality for short music preferences and mood notes.

## Consequences and trade-offs
- Requires `ollama pull nomic-embed-text` once on the user's machine.
- Unit/CI tests use `FakeEmbeddingProvider` (deterministic unit vectors) so offline tests never require Ollama.

## Revisit when
- Multilingual (Hindi/Marathi Devanagari) semantic recall is added in v2 and requires a multilingual embedding model.
