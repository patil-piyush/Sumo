# 02. Requirements

## Functional requirements
| ID | Requirement |
|---|---|
| FR-01 | User can authenticate with Spotify via OAuth (PKCE) and the app refreshes tokens automatically |
| FR-02 | App discovers Spotify playback devices and targets the active/preferred one |
| FR-03 | User can play a track, album, artist or playlist by name |
| FR-04 | User can pause, resume, skip, go previous |
| FR-05 | User can set volume absolutely or relatively |
| FR-06 | User can toggle shuffle; agent may enable shuffle autonomously when playing a playlist if the setting allows |
| FR-07 | User can add a track to the queue (next or end) |
| FR-08 | User can like/save a track |
| FR-09 | User can add/remove tracks in playlists they own or collaborate on |
| FR-10 | User can create a playlist from a prompt/mood |
| FR-11 | User can create a playlist from their listening taste |
| FR-12 | Agent asks for playlist size if not given |
| FR-13 | Agent includes new songs unless disabled in settings |
| FR-14 | Agent creates playlists without asking only when the user explicitly asked, or the auto-create setting is on; otherwise asks for approval |
| FR-15 | Every track the agent adds must resolve to a real Spotify track ID |
| FR-16 | Wake phrase activates listening; commands are transcribed locally |
| FR-17 | Agent speaks short replies; replies can be muted in settings |
| FR-18 | UI shows chat, now playing, playlists, settings |
| FR-19 | User can switch model provider at runtime without losing memory |
| FR-20 | Agent remembers preferences, command history and taste across sessions |
| FR-21 | Ambiguous requests (several matches) are resolved by a defined rule (see docs/05) |
| FR-22 | Destructive actions (removing tracks) require confirmation unless explicit |
| FR-23 | Errors are reported in plain language with a suggested next step |

## Non-functional requirements
| ID | Requirement |
|---|---|
| NFR-01 | Audio never leaves the machine in v1 and is never stored |
| NFR-02 | Secrets (tokens, API keys) are never committed and are stored in the OS credential store or a git-ignored file |
| NFR-03 | Local API server binds to loopback only |
| NFR-04 | Text command to Spotify action: target under 3 seconds with a cloud model, measured and documented for local |
| NFR-05 | Voice command end to end: measured, documented, target a few seconds |
| NFR-06 | Runs on 16 GB RAM / 6 GB VRAM laptop alongside Spotify |
| NFR-07 | All Spotify calls go through one module so API changes touch one place |
| NFR-08 | Provider adapters share one interface; the golden suite runs against each |
| NFR-09 | Memory schema is provider-independent (plain text and structured data, fixed embedding model) |
| NFR-10 | Setup is documented so a new user can run it from a clean clone |
| NFR-11 | Respect Spotify rate limits with backoff |
| NFR-12 | Logs redact tokens and keys |
