# 07. Memory Design

## Goals
- Remember preferences, past commands and taste across sessions
- Survive switching model providers with no loss or corruption
- Stay simple to install and distribute (single local SQLite file, zero separate servers)

## Store (ADR-007, ADR-021, ADR-022)
- Single SQLite file (`src/memory/db.py`, WAL mode, foreign keys, forward-only `schema_version` migrations)
- Vector index: **`sqlite-vec==0.1.9`** `vec0` virtual table (`memory_vectors`) loaded natively in Windows Python 3.14.10's built-in `sqlite3` (3.50.4) — no `pysqlite3-binary` required
- Fixed local embedding model: **`nomic-embed-text`** (768-dim, ~274 MB, Apache-2.0 via Ollama `POST /api/embed`)
- Re-embedding migration path: `embeddings_meta` stores `(note_id, embedding_model_id, dimensions, updated_at)`. Changing models runs `SqliteVecStore.reembed_all(embedder)` from the plain-text `memory_notes` table.

## Memory layers
| Layer | Table | Content | Used for |
|---|---|---|---|
| Settings | `settings` | `new_songs_enabled=True` (ADR-012), `auto_create_playlists=False` (ADR-010), `default_playlist_size_policy="ask"` | Behavior toggles |
| Preferences | `preferences` | Explicit likes/dislikes, languages, genres, artists, habits (user-visible & deletable) | Personalizing & dislike filtering |
| Command log | `command_log` | Utterance, provider, model, tool calls, outcome, error code, latency | Context & auditing |
| Taste profile | `taste_snapshots` | Structured summary + `confidence` (`low`/`medium`/`high`) & `confidence_note` | Playlist generation & personalization |
| Playlist records | `playlists_created` | Spotify ID, name, prompt, requested vs added count, dropped candidates | History & auditing |
| Semantic memory | `memory_notes` + `memory_vectors` + `embeddings_meta` | Plain-text notes + 768-dim cosine vectors | Similarity recall |
| Conversation state | `conversations` + `messages` | Plain-text `user`/`assistant` turns | Short-term context |

## Taste profile build (`src/memory/taste.py`)
- Sources: `get_top_artists`, `get_top_tracks`, `get_recently_played`, user playlists (`list_playlists` + `get_playlist_items`, handling `track`, `episode`, `local`, `unknown`), and optional supplied `liked_tracks` *(note: locked Phase 1 `SpotifyClient` does not include a list-saved-tracks endpoint; noted as optional future ADR)*.
- Handles sparse data gracefully with an explicit `confidence` level (`low` / `medium` / `high`) and `confidence_note`.
- Rebuilds on demand or when older than `max_age_hours` (default 24h), never on every command.

## Provider independence
- Only plain text and structured fields are stored; no provider-specific message blobs.
- Verified by `tests/unit/test_memory_provider_swap.py`.

## Retrieval policy (`src/memory/retrieval.py`)
- **Always injected (budgeted):** up to 8 active preferences/dislikes and latest compact taste summary.
- **Semantic recall trigger:** only runs vector similarity (`k=3`) when the utterance references memory, past turns, mood, vibe, taste, or playlists (`should_recall_semantic`).
- **Context budget:** capped at `max_context_chars=1200` (~300 tokens) so memory never floods small local model contexts.

## Privacy and control
- All memory is local SQLite; secret-like patterns (`SPOTIFY_CLIENT_SECRET`, tokens, `Bearer`, private keys, `sk-...`) are rejected on write.
- `MemoryService.export_all()` exports structured JSON (no secrets); `wipe_all()` clears all rows while preserving schema.
