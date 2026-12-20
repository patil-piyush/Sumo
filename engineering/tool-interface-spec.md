# Agent Tool Interface Spec

Conventions
- Every tool returns a structured result: success flag, data, and a user-safe error message
- Tools never throw raw API errors to the agent; they map to the error taxonomy in docs/04
- Track references use Spotify URIs/IDs resolved via search; names are never passed to playback directly
- The agent may call at most N tools per turn (limit set in Phase 2)

## search_music
- Purpose: find tracks, artists, albums, playlists
- Inputs: query text; type (track, artist, album, playlist); optional artist hint; limit
- Output: ranked candidates with ID/URI, name, artist(s), album, a confidence hint
- Notes: caller handles Hindi/Marathi spelling variants with multiple queries

## play
- Purpose: start playback
- Inputs: target (URI or list of URIs, or context URI for album/artist/playlist); optional device; optional start position; shuffle flag
- Output: what started playing, on which device
- Errors: no device, premium required, not found

## playback_control
- Inputs: action (pause, resume, next, previous, shuffle_on, shuffle_off)
- Output: new playback state

## set_volume
- Inputs: mode (absolute or relative); value
- Output: new volume
- Notes: some devices do not support remote volume; return a clear message

## queue_add
- Inputs: track URI; position (next or end)
- Output: queued item and queue position if known
- Notes: "next" semantics depend on Spotify's queue behavior (**VERIFY**)

## like_track
- Inputs: track URI (default current track)
- Output: saved status
- Notes: **VERIFY** endpoint after Feb 2026 changes

## list_playlists
- Inputs: optional name filter
- Output: playlists with ID, name, owner, whether editable

## playlist_add
- Inputs: playlist ID; list of track URIs; optional position
- Output: count added, duplicates skipped
- Errors: not owner/collaborator

## playlist_remove
- Inputs: playlist ID; list of track URIs
- Output: count removed
- Policy: confirmation per docs/05

## create_playlist
- Inputs: name; description; list of track URIs; public flag (default private)
- Output: playlist ID and link
- Policy: only after size known and confirmation rules satisfied

## get_taste_summary
- Inputs: optional scope (short, medium, long term)
- Output: structured taste profile (artists, genres, languages, moods) plus text summary

## get_now_playing
- Output: track, artist, album, progress, device, shuffle, volume

## Memory tools
- remember_preference: key, value, source (stated by user)
- recall: query -> relevant stored notes

## Tool-selection hints for small models
- Keep tool descriptions to one or two sentences
- Prefer fewer, broader tools if the golden suite shows confusion (for example merge pause/resume/skip into playback_control, already done)
