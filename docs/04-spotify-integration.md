# 04. Spotify Integration

## Constraints learned during research (verified against Spotify docs, 2026-12-20)
- **Premium required:** Development Mode apps require the app owner to have active Spotify Premium; playback control also requires Premium. If Premium lapses, requests fail (typically `403`).
- **Authorized users:** Development Mode apps are limited to **5 authorized test users**.
- **Client IDs & shared quota:** Originally limited to 1 Client ID per developer in Feb 2026; subsequently updated by Spotify to allow up to **25 Development Mode Client IDs per developer account sharing one quota pool**. Quota exhaustion returns HTTP `429` with JSON `"reason": "QUOTA_EXCEEDED"`.
- **Search cap:** `GET /v1/search` is capped at **10 results per request** in Development Mode.
- **Redirect URI rules:** `localhost` is **disallowed**. Loopback HTTP must use an explicit IP literal with port (`http://127.0.0.1:PORT/callback` or `http://[::1]:PORT/callback`) or HTTPS. Confirmed sum default: `http://127.0.0.1:8765/callback`.
- **Playlist item reads:** Limited to playlists the user owns or collaborates on.
- **Removed/changed fields & endpoints (Feb 2026 Web API update):**
  - Some fields (for example `popularity` and `followers`) were removed from track/album/artist objects.
  - Library endpoints unified to URI-based batch endpoints: `PUT /v1/me/library`, `DELETE /v1/me/library`, `GET /v1/me/library/contains` (replacing `/me/tracks`, `/me/albums`, etc.).
  - Playlist creation unified to `POST /v1/me/playlists` (replacing `POST /v1/users/{user_id}/playlists`).
  - Playlist item endpoints renamed to `GET/POST/DELETE /v1/playlists/{playlist_id}/items` (replacing `/tracks`).
  - Several recommendation-style endpoints are restricted for new Development Mode apps.
- Sources: [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), Spotify Web API Reference & Feb 2026 Changelog (`developer.spotify.com`). Every endpoint below remains marked **VERIFY (live)** until tested on the owner's account in Phase 1 Step 9.

## Implications for the open-source model
- Every user creates their own Spotify developer app and uses their own Premium account (bring your own Client ID, ADR-009).
- No shared client secret is distributed; use OAuth 2.0 Authorization Code with PKCE.
- Setup instructions are documented in `engineering/dev-setup.md` and `README.md`.

## Authentication (PKCE)
- Flow: OAuth 2.0 Authorization Code with PKCE (`S256` code challenge, cryptographic `state`).
- Token endpoint: `POST https://accounts.spotify.com/api/token` (`application/x-www-form-urlencoded`, passing `client_id` — no secret).
- Redirect URI: `http://127.0.0.1:8765/callback` (local callback server binds strictly to `127.0.0.1`).
- Token storage: OS credential store via `keyring` (`sumo-spotify`, ADR-017). Never written into the repo.
- Refresh: Automatic before expiry (60 s safety margin) and once on `401`. If refresh fails with `invalid_grant` (400), stored tokens are cleared and the user is prompted to re-authenticate.
- Minimum required scopes:
  - `user-read-playback-state`, `user-modify-playback-state`, `user-read-currently-playing`
  - `playlist-read-private`, `playlist-read-collaborative`, `playlist-modify-private`, `playlist-modify-public`
  - `user-library-read`, `user-library-modify`
  - `user-top-read`, `user-read-recently-played`

## Playback approach
- Use Spotify Connect via the Web API: the agent controls an existing device (the Spotify desktop app on the laptop, ADR-003).
- Web Playback SDK (in-app player) is deferred to v2 because of DRM/shell complications and a reported dev-mode connection issue (**VERIFY** before attempting).
- Device selection: prefer the active device; else the user's preferred device ID if present; else raise a distinct `NoActiveDeviceError` listing available devices if any.

## Capability matrix (endpoints & live VERIFY status)
| Feature | Endpoint (Feb 2026 spec) | Scope | Live Status | Date | Observed response / limit |
|---|---|---|---|---|---|
| List devices | `GET /v1/me/player/devices` | `user-read-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Playback state | `GET /v1/me/player` | `user-read-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Search catalog | `GET /v1/search` | (none beyond auth) | VERIFY (live) | — | Expected cap: 10 per type |
| Play / start context | `PUT /v1/me/player/play` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Pause | `PUT /v1/me/player/pause` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Resume | `PUT /v1/me/player/play` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Next track | `POST /v1/me/player/next` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Previous track | `POST /v1/me/player/previous` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Set volume | `PUT /v1/me/player/volume` | `user-modify-playback-state` | VERIFY (live) | — | Some devices reject remote volume |
| Set shuffle | `PUT /v1/me/player/shuffle` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Add to queue | `POST /v1/me/player/queue` | `user-modify-playback-state` | VERIFY (live) | — | Pending owner CLI run |
| Like / save track | `PUT /v1/me/library?uris=...` | `user-library-modify` | VERIFY (live) | — | Feb 2026 unified endpoint |
| Unlike / remove track | `DELETE /v1/me/library?uris=...` | `user-library-modify` | VERIFY (live) | — | Feb 2026 unified endpoint |
| Check track saved | `GET /v1/me/library/contains?uris=...` | `user-library-read` | VERIFY (live) | — | Feb 2026 unified endpoint |
| List playlists | `GET /v1/me/playlists` | `playlist-read-private` | VERIFY (live) | — | Pending owner CLI run |
| Read playlist metadata | `GET /v1/playlists/{id}` | `playlist-read-private` | VERIFY (live) | — | Pending owner CLI run |
| Read playlist items | `GET /v1/playlists/{id}/items` | `playlist-read-private` | VERIFY (live) | — | Feb 2026 endpoint; own/collab only |
| Create playlist | `POST /v1/me/playlists` | `playlist-modify-private` / `public` | VERIFY (live) | — | Feb 2026 endpoint |
| Add playlist items | `POST /v1/playlists/{id}/items` | `playlist-modify-private` / `public` | VERIFY (live) | — | Feb 2026 endpoint |
| Remove playlist items | `DELETE /v1/playlists/{id}/items` | `playlist-modify-private` / `public` | VERIFY (live) | — | Feb 2026 endpoint |
| Top items | `GET /v1/me/top/{type}` | `user-top-read` | VERIFY (live) | — | Pending owner CLI run |
| Recently played | `GET /v1/me/player/recently-played` | `user-read-recently-played` | VERIFY (live) | — | Pending owner CLI run |

## Search behavior
- Request limit is clamped to `1..10` by default to match Development Mode caps (**VERIFY** live if higher values are rejected or clamped by Spotify).
- Multi-language catalog (Hindi, Marathi): try title plus artist; fall back to title only; show top matches when unsure (caller logic in Phase 2).

## Rate limits and errors
- Honor HTTP `429` `Retry-After` header with capped exponential backoff (do not sleep unboundedly).
- Detect `429` JSON `reason == "QUOTA_EXCEEDED"` and map to `QuotaExceededError` immediately without retrying.
- Error taxonomy (all carry user-readable messages):
  - `UnauthorizedError` (401 / revoked token / `invalid_grant`)
  - `PremiumRequiredError` (403 with `PREMIUM_REQUIRED` reason/message)
  - `NoActiveDeviceError` (404 with `NO_ACTIVE_DEVICE` reason or local device check)
  - `NotFoundError` (404 resource missing)
  - `ForbiddenError` (403 restricted endpoint / non-owned playlist / insufficient scope)
  - `RateLimitError` (429 transient rate limit after retries exhausted or retry cap exceeded)
  - `QuotaExceededError` (429 `QUOTA_EXCEEDED`)
  - `ServerError` (5xx)
  - `NetworkError` (timeout / connection error)

## Module boundary
- `src/spotify/` owns all Spotify HTTP, auth, token storage, models, and error mapping.
- No imports from `agent`, `api`, `memory`, `providers`, or `voice`.
- Mockable via `httpx.MockTransport` for unit tests; opt-in live tests live in `tests/contract/test_spotify_live.py`.

## Policy notes (see docs/11)
- Follow Spotify's developer terms and design/attribution guidelines. **VERIFY** restrictions on using Spotify content with ML/AI (for example training models) and keep taste handling strictly to inference-time use.
