# 04. Spotify Integration

## Constraints learned during research (verified against Spotify docs, 2026-12-20)
- **Premium required:** Development Mode apps require the app owner to have active Spotify Premium; playback control also requires Premium. If Premium lapses, requests fail (typically `403`).
- **Authorized users:** Development Mode apps are limited to **5 authorized test users**.
- **Client IDs & shared quota:** Originally limited to 1 Client ID per developer in Feb 2026; subsequently updated by Spotify to allow up to **25 Development Mode Client IDs per developer account sharing one quota pool**. Quota exhaustion returns HTTP `429` with JSON `"reason": "QUOTA_EXCEEDED"`.
- **Search cap:** `GET /v1/search` is capped at **10 results per request** in Development Mode (confirmed live 2026-12-20: returned `10/16` tracks, `10/24` artists, `10/15` albums, `6/22` playlists with nulls filtered). `SpotifyClient` defaults to `enforce_search_cap=True` (clamps to 10; can be disabled for non-Dev-Mode apps or testing).
- **Redirect URI rules:** `localhost` is **disallowed**. Loopback HTTP must use an explicit IP literal with port (`http://127.0.0.1:PORT/callback` or `http://[::1]:PORT/callback`) or HTTPS. Confirmed default: `http://127.0.0.1:8765/callback`.
- **Playlist item reads:** Limited to playlists the user owns or collaborates on.
- **Batch limits (enforced automatically by `SpotifyClient`):**
  - Library endpoints (`PUT/DELETE/GET /v1/me/library`, `/contains`): chunked at **40 URIs** per request.
  - Playlist modification endpoints (`POST/DELETE /v1/playlists/{id}/items`): chunked at **100 URIs** per request (advancing `position` and chaining `snapshot_id`).
- **Removed/changed fields & endpoints (Feb 2026 Web API update):**
  - Some fields (for example `popularity` and `followers`) were removed from track/album/artist objects.
  - Library endpoints unified to URI-based batch endpoints: `PUT /v1/me/library`, `DELETE /v1/me/library`, `GET /v1/me/library/contains` — **verified live 2026-12-20**.
  - Playlist creation unified to `POST /v1/me/playlists` — **verified live 2026-12-20**.
  - Playlist item endpoints renamed to `GET/POST/DELETE /v1/playlists/{playlist_id}/items` — **verified live 2026-12-20**.
  - Several recommendation-style endpoints are restricted for new Development Mode apps.
- Sources: [Spotify Developer Dashboard](https://developer.spotify.com/dashboard), Spotify Web API Reference & Feb 2026 Changelog (`developer.spotify.com`).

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

## Playback approach & documented behavior
- Use Spotify Connect via the Web API: the agent controls an existing device (the Spotify desktop app on the laptop, ADR-003).
- Web Playback SDK (in-app player) is deferred to v2 because of DRM/shell complications and a reported dev-mode connection issue (**VERIFY** before attempting).
- Device selection: prefer the active device; else the user's preferred device ID if present; else raise a distinct `NoActiveDeviceError` listing available devices if any.
- **State-aware idempotent `pause()` and `resume()`:** Both check `get_playback_state()` before issuing the command and return `False` (no-op success) when already paused/playing. If a concurrent race triggers `RestrictionViolatedError`, state is re-checked and `False` is returned if playback is already in the desired state.
- **`previous_track()` behavior at track start / no history:** Calls `POST /v1/me/player/previous`. When Spotify accepts it, Spotify's own rule applies (previous track or restart at `0:00`). When Spotify rejects it with `RestrictionViolatedError` (no previous track / `skipping_prev_disallowed`), the default behavior is to **raise `RestrictionViolatedError`** so callers can respond honestly. Callers that prefer restarting from `0:00` can pass `restart_if_restricted=True` (issues `PUT /v1/me/player/seek?position_ms=0`).

## Capability matrix (endpoints & live VERIFY status)
| Feature | Endpoint (Feb 2026 spec) | Scope | Live Status | Date | Observed response / limit |
|---|---|---|---|---|---|
| List devices | `GET /v1/me/player/devices` | `user-read-playback-state` | PASS | 2026-12-20 | `1 device(s): DESKTOP-5S9I11Q (active)` |
| Select device | (uses `get_devices`) | `user-read-playback-state` | PASS | 2026-12-20 | `Selected DESKTOP-5S9I11Q (Computer)` |
| Transfer playback | `PUT /v1/me/player` | `user-modify-playback-state` | VERIFY (live) | — | Implemented & unit-tested; only 1 device online during test run |
| Playback state | `GET /v1/me/player` | `user-read-playback-state` | PASS | 2026-12-20 | `playing=False, track=Instant Crush (feat. Julian Casablancas), shuffle=False` |
| Read queue | `GET /v1/me/player/queue` | `user-read-playback-state` | PASS | 2026-12-20 | `current=track, upcoming=1` |
| Search catalog | `GET /v1/search` | (none beyond auth) | PASS | 2026-12-20 | `tracks=10/16, artists=10/24, albums=10/15, playlists=6/22` (Dev Mode cap: 10) |
| Play context | `PUT /v1/me/player/play` | `user-modify-playback-state` | PASS | 2026-12-20 | Started playlist `'Relaxing English Songs✨'`; confirmed `playing=True` |
| Pause (idempotent) | `PUT /v1/me/player/pause` | `user-modify-playback-state` | PASS | 2026-12-20 | `changed=True, confirmed=True, repeat_noop=True` |
| Resume (idempotent) | `PUT /v1/me/player/play` | `user-modify-playback-state` | PASS | 2026-12-20 | `changed=True, confirmed=True, repeat_noop=True` |
| Next track | `POST /v1/me/player/next` | `user-modify-playback-state` | PASS | 2026-12-20 | `Skipped next` |
| Previous track | `POST /v1/me/player/previous` | `user-modify-playback-state` | PASS | 2026-12-20 | `Skipped previous` (default raises `RestrictionViolatedError` if disallowed) |
| Set volume | `PUT /v1/me/player/volume` | `user-modify-playback-state` | PASS | 2026-12-20 | `volume=50%` |
| Set shuffle | `PUT /v1/me/player/shuffle` | `user-modify-playback-state` | PASS | 2026-12-20 | `shuffle=False` |
| Add to queue | `POST /v1/me/player/queue` | `user-modify-playback-state` | PASS | 2026-12-20 | Queued `spotify:track:2cGxRwrMyEAp8dEbuZaVv6` |
| Like / save item(s) | `PUT /v1/me/library?uris=...` | `user-library-modify` | PASS | 2026-12-20 | `liked_after_save=True` (chunked at 40 URIs) |
| Unlike / remove item(s) | `DELETE /v1/me/library?uris=...` | `user-library-modify` | PASS | 2026-12-20 | Restored original state (`restored=True`, chunked at 40 URIs) |
| Check item(s) saved | `GET /v1/me/library/contains?uris=...` | `user-library-read` | PASS | 2026-12-20 | `liked=False` (chunked at 40 URIs) |
| List playlists | `GET /v1/me/playlists` | `playlist-read-private` | PASS | 2026-12-20 | `10/34 playlist(s) (has_next=True)` |
| Read playlist metadata | `GET /v1/playlists/{id}` | `playlist-read-private` | VERIFY (live) | — | Implemented & unit-tested; not directly called in `all` summary |
| Read playlist items | `GET /v1/playlists/{id}/items` | `playlist-read-private` | PASS | 2026-12-20 | Returned typed `Page[PlaylistItem]` (`items_after_add=1/1`) |
| Create playlist | `POST /v1/me/playlists` | `playlist-modify-private` / `public` | PASS | 2026-12-20 | Created `7C7wNFa0brT2y2pc3gOEhd` |
| Add playlist items | `POST /v1/playlists/{id}/items` | `playlist-modify-private` / `public` | PASS | 2026-12-20 | `items_after_add=1/1` (chunked at 100 URIs) |
| Remove playlist items | `DELETE /v1/playlists/{id}/items` | `playlist-modify-private` / `public` | PASS | 2026-12-20 | `removed=ok` (chunked at 100 URIs) |
| Top tracks | `GET /v1/me/top/tracks` | `user-top-read` | PASS | 2026-12-20 | `5/84 track(s)` |
| Top artists | `GET /v1/me/top/artists` | `user-top-read` | PASS | 2026-12-20 | `2/2 artist(s)` |
| Recently played | `GET /v1/me/player/recently-played` | `user-read-recently-played` | PASS | 2026-12-20 | `0 item(s) (has_next=False)` — accessible; empty at test time |

## Search behavior
- Request limit is clamped to `1..10` by default (`enforce_search_cap=True`) to match Development Mode caps. `SearchResult.limit_capped` reports when clamping occurred.
- Multi-language catalog (Hindi, Marathi): try title plus artist; fall back to title only; show top matches when unsure (caller logic in Phase 2).

## Rate limits and errors
- Honor HTTP `429` `Retry-After` header with capped exponential backoff (do not sleep unboundedly).
- Detect `429` JSON `reason == "QUOTA_EXCEEDED"` and map to `QuotaExceededError` immediately without retrying.
- Error taxonomy (all carry user-readable messages):
  - `UnauthorizedError` (401 / revoked token / `invalid_grant`)
  - `PremiumRequiredError` (403 with `PREMIUM_REQUIRED` reason/message)
  - `RestrictionViolatedError` (403 `"Restriction violated"` / player command state violation — **not** a subclass of `ForbiddenError`; carries `restriction_reason` when Spotify provides one)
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
