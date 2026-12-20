# 01. Scope (v1)

## Platform
- Windows laptop, desktop app, single user
- Spotify only; Premium account required
- Python backend, React UI, desktop shell added late (Tauri)

## v1 features
### Playback
- Play a specific song, artist, album
- Play an existing playlist (own or collaborative)
- Pause, resume, next, previous
- Volume (absolute and relative)
- Shuffle: user toggle, and agent can turn it on by itself when appropriate
### Queue
- Add to queue ("add this next", "add to the end")
### Library
- Like/save the current or named song
- Add songs to, and remove songs from, existing playlists (owned or collaborative)
### Playlist creation
- From a mood/prompt ("calm Marathi evening songs")
- From the user's listening taste
- Size rules: the user states the size; if not stated the agent asks once
- New-songs discovery: included by default, setting to turn it off
- Confirmation rules:
  - User explicitly asks to create: create immediately
  - Agent proposes creating one: ask for approval
  - Setting: allow the agent to create playlists without asking (default off)
### Voice
- Custom wake word/phrase (Alexa-like)
- Default voice language: English
- Spoken replies (text-to-speech)
- Browser speech recognition is not used; speech runs locally in Python (see ADR-005)
### UI (desktop app, minimal, dark, Spotify-like)
- Chat/command box
- Now-playing player
- Playlist view
- Settings screen
### AI and memory
- Ollama (local) is the default; placeholders and adapters for OpenAI, Gemini, Claude
- Runtime switching from settings
- Persistent memory of commands, preferences and taste, independent of the model

## Music taste context (affects search and playlist quality)
- Languages: English, Hindi, Marathi
- Genres: all genres available on Spotify

## Settings (v1)
- Active model provider and model name; API keys per provider
- Include new songs in generated playlists (on/off)
- Allow agent to create playlists without asking (on/off)
- Wake phrase and wake sensitivity
- Voice replies on/off; TTS voice
- Default playlist size behavior (ask vs. fixed number)
- Playback device preference

## Out of scope for v1
- Other music apps (only if official APIs appear later)
- Phone app, Raspberry Pi
- Multi-user accounts
- Offline Hindi/Marathi voice
- Lyrics, podcasts, audiobooks, social/sharing

## Future scope
- v2: larger multilingual speech models (Hindi, Marathi), better wake word tuning
- Raspberry Pi and phone clients using the same backend
- Optional in-app player via Spotify Web Playback SDK
- Other music services if APIs become available
- Lyrics, podcasts, audiobooks, sharing
