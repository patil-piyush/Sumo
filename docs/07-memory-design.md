# 07. Memory Design

## Goals
- Remember preferences, past commands and taste across sessions
- Survive switching model providers with no loss or corruption
- Stay simple to install and distribute (no separate database server)

## Store
- SQLite (single local file) plus a local vector index (sqlite-vec or Chroma; decide in Phase 3)
- See ADR-007 for why not Neo4j or MongoDB

## Memory layers
| Layer | Content | Written when | Used for |
|---|---|---|---|
| Settings | App and agent settings | User changes settings | Behavior toggles |
| Preferences | Stated likes/dislikes, languages, habits | User states or confirms | Personalizing playlists/replies |
| Command log | Utterance, tool calls, outcome, time | Every turn | Context, debugging, "play what I played yesterday" |
| Taste profile | Summary of top artists/tracks/genres/languages | Rebuilt periodically from Spotify data plus log | Playlist generation |
| Semantic memory | Embedded notes and summaries | After notable turns | Retrieval for relevant context |
| Conversation state | Current session turns | During a session | Short-term context |

## Taste profile build
- Inputs: Spotify top items (short/medium/long term), recently played, liked songs if available, command log signals (skips, repeats)
- Output: structured summary (artists, genres, languages, moods, time-of-day patterns) plus a short text description
- Rebuild on schedule (for example daily) or on demand; keep prior versions for comparison
- **VERIFY** which Spotify taste endpoints are available in Development Mode

## Provider independence
- Store plain text and structured fields only
- Use one fixed local embedding model for all vectors; if it ever changes, re-embed from text
- Never store provider-specific message formats; convert at the provider boundary

## Retrieval policy
- Always include: relevant settings/preferences and a short taste summary
- Retrieve by similarity only when the request references the past or style ("like last time")
- Keep injected memory short to protect small-model context limits

## Privacy and control
- All memory is local
- User can view, export and delete memory from settings
- No audio stored
- Spotify-derived data is used at inference time only (see docs/11)

## Retention
- Command log: keep full detail for a limited window, then summarize
- Taste snapshots: keep a limited history
- Exact windows are set in Phase 3 and exposed in settings

## Schema
- See engineering/data-model.md
