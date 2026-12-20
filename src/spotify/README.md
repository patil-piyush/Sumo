# spotify
- Responsibility: the only code that calls Spotify (PKCE auth, OS token storage, devices, transfer, playback, queue, library, playlists, taste data)
- Public interface: `SpotifyAuth`, `SpotifyClient` (with `Page`, `PlaylistItem`, `QueueState`, idempotent `pause`/`resume`, `transfer_playback`, `get_queue`, batch chunking at 40/100, and `enforce_search_cap`), `SpotifyHttpClient`, typed Pydantic models, and error taxonomy (`SpotifyError` subclasses including `RestrictionViolatedError`)
- Must not: import `agent`, `api`, `memory`, `providers`, or `voice`; contain prompt or policy logic; write tokens inside the repository
- See: `docs/04-spotify-integration.md`, ADR-003, ADR-009, ADR-016, ADR-017
