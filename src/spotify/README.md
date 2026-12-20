# spotify
- Responsibility: the only code that calls Spotify (PKCE auth, OS token storage, devices, playback, queue, library, playlists, taste data)
- Public interface: `SpotifyAuth`, `SpotifyClient`, `SpotifyHttpClient`, typed Pydantic models (`Track`, `Album`, `Artist`, `Playlist`, `Device`, `PlaybackState`, `SearchResult`, `RecentlyPlayedItem`), and error taxonomy (`SpotifyError` subclasses)
- Must not: import `agent`, `api`, `memory`, `providers`, or `voice`; contain prompt or policy logic; write tokens inside the repository
- See: `docs/04-spotify-integration.md`, ADR-003, ADR-009, ADR-016, ADR-017
