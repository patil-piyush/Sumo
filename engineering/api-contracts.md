# Local API Contracts (draft)

General
- Base: loopback only; JSON; a local session token header required (recommended)
- Errors: consistent error object with code, message, hint
- Versioned prefix (v1)

## HTTP endpoints
| Area | Endpoint (conceptual) | Purpose |
|---|---|---|
| Auth | start Spotify login / status / logout | PKCE flow and connection state |
| Chat | send message | Submit a text command; returns turn ID |
| Chat | approve / decline action | Respond to an approval card |
| Playback | get state; control actions | Mirrors tools for UI buttons |
| Playlists | list; get tracks | For the playlist view |
| Settings | get / update | All settings in docs/01 |
| Providers | list; test connection; select | Model switching |
| Memory | view; export; delete | Privacy controls |
| Voice | status; mute; push-to-talk start/stop | Mic control |
| Health | status | Backend, Spotify, model, voice readiness |

## WebSocket events (server to UI)
- playback_state: track, progress, device, volume, shuffle
- agent_event: thinking, tool_started, tool_finished, reply_chunk, reply_done
- approval_request: proposed action with details and an ID
- voice_state: idle, listening, thinking, speaking, muted
- settings_changed
- error: user-facing error with hint

## WebSocket events (UI to server)
- subscribe
- cancel_turn

## Design notes
- UI is a thin client: no business logic
- Playback state is pushed on change and polled from Spotify on an interval
- Long turns stream partial replies
