# Configuration and Settings

## Two kinds of configuration
- **Environment/config (developer, install-time):** Spotify client ID, redirect URI, server port, paths, log level
- **User settings (runtime, stored in the database):** everything in the settings screen

## Environment variables (names, no values)
- SPOTIFY_CLIENT_ID
- SPOTIFY_REDIRECT_URI
- APP_PORT
- DATA_DIR
- LOG_LEVEL
- OLLAMA_HOST
- Optional: provider API keys (preferred storage is the OS credential store)

## User settings and defaults
| Setting | Default |
|---|---|
| Provider / model | Ollama / chosen in Phase 2 |
| Include new songs in generated playlists | On |
| Allow agent to create playlists without asking | Off |
| Allow agent to enable shuffle by itself | On (**decide**, open question Q12) |
| Default playlist size behavior | Ask |
| Wake phrase | Chosen in Phase 5 |
| Wake sensitivity | Medium |
| Voice replies | On |
| TTS voice | Default local voice |
| Preferred playback device | Active device |
| Memory retention | Defaults set in Phase 3 |

## Rules
- Secrets never stored in the settings table
- Every setting has a default, a type, and validation
- Changes apply without restart where possible
