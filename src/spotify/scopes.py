"""Minimal Spotify OAuth scopes required by Phase 1 capabilities."""

from __future__ import annotations

# Grouped by capability to keep the grant minimal and auditable.
CAPABILITY_SCOPES: dict[str, tuple[str, ...]] = {
    "playback_read": ("user-read-playback-state", "user-read-currently-playing"),
    "playback_control": ("user-modify-playback-state",),
    "playlists_read": ("playlist-read-private", "playlist-read-collaborative"),
    "playlists_write": ("playlist-modify-private", "playlist-modify-public"),
    "library": ("user-library-read", "user-library-modify"),
    "taste": ("user-top-read", "user-read-recently-played"),
}

DEFAULT_SCOPES: tuple[str, ...] = tuple(
    dict.fromkeys(scope for scopes in CAPABILITY_SCOPES.values() for scope in scopes)
)
