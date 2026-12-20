# Data Model (SQLite, draft)

Principles: plain text and structured fields only; no provider-specific blobs; migrations versioned.

## Tables (conceptual)
### settings
- key, value (JSON text), updated_at

### preferences
- id, category (language, genre, artist, habit, dislike), content (text), source (user_stated), created_at, updated_at, active flag

### command_log
- id, timestamp, input_mode (voice/text), utterance, provider, model, tool_calls (JSON text), outcome (success/failure), error_code, latency_ms

### conversations and messages
- conversation: id, started_at
- message: id, conversation_id, role, content, created_at
- Used for session context; trimmed by retention policy

### taste_snapshots
- id, created_at, source_range (short/medium/long), summary_json, summary_text

### playlists_created
- id, spotify_playlist_id, name, prompt, size_requested, new_songs_enabled, created_at, dropped_candidates (JSON text)

### memory_notes
- id, text, tags, created_at, embedding_model_id

### embeddings (or vector table)
- note_id, vector; embedding_model_id recorded for re-embedding

### spotify_cache (optional)
- cached track metadata keyed by URI with fetched_at (respect Spotify caching rules, VERIFY)

## Indexes and constraints
- command_log by timestamp
- preferences by category and active
- memory_notes by tag

## Migrations
- Schema version table; forward-only migrations kept in the repo

## Export and deletion
- Export: JSON dump of all tables except secrets
- Delete: per-table and full wipe from settings
