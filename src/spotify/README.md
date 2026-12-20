# spotify
- Responsibility: the only code that calls Spotify (auth, devices, playback, queue, library, playlists, taste data)
- Interface: typed functions returning typed results and mapped errors
- Must not: import agent/api/memory; contain prompt or policy logic
- See: docs/04-spotify-integration.md
