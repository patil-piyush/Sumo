# 04. Spotify Integration

## Constraints learned during research (as of Dec 2026)
- Development Mode apps require the app owner to have active Spotify Premium; the app stops working if Premium lapses
- New apps are limited to five users
- Playlist item reads are limited to playlists the user owns or collaborates on
- Some fields (for example popularity and followers) were removed from track/album/artist objects
- Library save/remove endpoints were changed in the Feb 2026 update
- Several recommendation-style endpoints are restricted for new apps
- Source: Spotify developer blog (Feb 2026 update) and migration guide; **VERIFY** current state at each phase

## Implications for the open-source model
- Every user creates their own Spotify developer app and uses their own Premium account (bring your own client ID)
- No shared client secret is distributed; use the PKCE flow
- Document these steps clearly in the README

## Authentication
- OAuth 2.0 Authorization Code with PKCE
- Redirect URI: use a loopback address. **VERIFY** Spotify's current redirect URI rules (loopback IP literal rather than "localhost" is expected)
- Tokens stored in the OS credential store; refresh automatically before expiry
- Scopes (request the minimum needed):
  - user-read-playback-state, user-modify-playback-state, user-read-currently-playing
  - playlist-read-private, playlist-read-collaborative, playlist-modify-private, playlist-modify-public
  - user-library-read, user-library-modify
  - user-top-read, user-read-recently-played

## Playback approach
- Use Spotify Connect via the Web API: the agent controls an existing device (the Spotify desktop app on the laptop)
- The Web Playback SDK (in-app player) is deferred to v2 because of DRM/shell complications and a reported dev-mode connection issue (**VERIFY** before attempting)
- Device selection: prefer the active device; else the user's preferred device from settings; else prompt

## Capability matrix
| Feature | Spotify capability needed | Notes |
|---|---|---|
| Play track/album/artist/playlist | Search + start playback with context/URIs | Resolve names to URIs first |
| Pause/resume/next/previous | Playback control | Needs Premium and a device |
| Volume | Set playback volume | Some devices do not support remote volume |
| Shuffle | Toggle shuffle | |
| Queue | Add item to queue | |
| Like song | Library save | **VERIFY** endpoint after Feb 2026 changes |
| Create playlist | Create playlist for user | |
| Add/remove tracks | Playlist modification | Own/collaborative playlists only |
| List user playlists | Read playlists | |
| Taste data | Top items, recently played | **VERIFY** availability in Development Mode |
| Now-playing state | Playback state | Poll on an interval; push to UI |

## Search behavior
- **VERIFY** search result limits (reduced in the 2026 changes) and plan for multiple queries per candidate
- Multi-language catalog (Hindi, Marathi): try title plus artist; fall back to title only; show top matches when unsure

## Rate limits and errors
- Honor 429 retry-after; exponential backoff with a cap
- Error taxonomy mapped to user-facing messages: no device, premium required, token expired/revoked, not found, forbidden (not owned playlist), rate limited, network

## Module boundary
- One Python module owns all Spotify calls; the rest of the app uses its typed functions
- Mockable for tests; recorded fixtures for contract tests

## Policy notes (see docs/11)
- Follow Spotify's developer terms and design/attribution guidelines. **VERIFY** restrictions on using Spotify content with ML/AI (for example training models) and keep taste handling to inference-time use
