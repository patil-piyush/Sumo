"""Typed Pydantic models for Spotify domain objects and auth tokens."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

SearchType = Literal["track", "artist", "album", "playlist"]
TimeRange = Literal["short_term", "medium_term", "long_term"]
TopItemType = Literal["tracks", "artists"]
ItemKind = Literal["track", "episode", "unknown"]

T = TypeVar("T")


class SpotifyModel(BaseModel):
    """Base model ignoring unknown Spotify fields for forward compatibility."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class Page(SpotifyModel, Generic[T]):  # noqa: UP046
    """Paginated response wrapper preserving Spotify pagination metadata."""

    items: tuple[T, ...] = ()
    total: int | None = None
    limit: int = 0
    offset: int = 0
    has_next: bool = False
    next_url: str | None = None


class Artist(SpotifyModel):
    """Simplified or full Spotify artist."""

    id: str
    uri: str
    name: str
    genres: tuple[str, ...] = ()
    external_url: str | None = None


class Album(SpotifyModel):
    """Simplified or full Spotify album."""

    id: str
    uri: str
    name: str
    artists: tuple[Artist, ...] = ()
    release_date: str | None = None
    total_tracks: int | None = None
    external_url: str | None = None


class Track(SpotifyModel):
    """Spotify track."""

    id: str
    uri: str
    name: str
    artists: tuple[Artist, ...] = ()
    album: Album | None = None
    duration_ms: int = 0
    explicit: bool = False
    is_local: bool = False
    external_url: str | None = None


class Episode(SpotifyModel):
    """Spotify podcast/show episode."""

    id: str
    uri: str
    name: str
    show_name: str | None = None
    duration_ms: int = 0
    external_url: str | None = None


class PlaylistItem(SpotifyModel):
    """Typed entry in a playlist or playback queue (track, episode, or unknown)."""

    item_type: ItemKind
    track: Track | None = None
    episode: Episode | None = None
    added_at: str | None = None
    is_local: bool = False


class Playlist(SpotifyModel):
    """Spotify playlist metadata."""

    id: str
    uri: str
    name: str
    description: str = ""
    owner_id: str | None = None
    owner_name: str | None = None
    collaborative: bool = False
    public: bool | None = None
    total_items: int | None = None
    snapshot_id: str | None = None
    external_url: str | None = None


class Device(SpotifyModel):
    """Spotify Connect playback device."""

    id: str | None = None
    name: str
    type: str = "Unknown"
    is_active: bool = False
    is_private_session: bool = False
    is_restricted: bool = False
    volume_percent: int | None = None
    supports_volume: bool = True


class PlaybackState(SpotifyModel):
    """Current Spotify Connect playback state."""

    is_playing: bool = False
    device: Device | None = None
    track: Track | None = None
    progress_ms: int | None = None
    shuffle_state: bool = False
    repeat_state: str = "off"
    timestamp_ms: int | None = None


class QueueState(SpotifyModel):
    """Snapshot of the user's currently playing item and upcoming queue."""

    currently_playing: PlaylistItem | None = None
    queue: tuple[PlaylistItem, ...] = ()


class RecentlyPlayedItem(SpotifyModel):
    """Single entry from the user's recently played history."""

    track: Track
    played_at: str


class SearchResult(SpotifyModel):
    """Typed results returned by search(), including per-type pagination totals."""

    tracks: tuple[Track, ...] = ()
    artists: tuple[Artist, ...] = ()
    albums: tuple[Album, ...] = ()
    playlists: tuple[Playlist, ...] = ()
    tracks_total: int | None = None
    artists_total: int | None = None
    albums_total: int | None = None
    playlists_total: int | None = None
    limit_capped: bool = False


class TokenData(SpotifyModel):
    """OAuth token set persisted in the OS credential store."""

    access_token: str
    token_type: str = "Bearer"
    refresh_token: str | None = None
    scope: str = ""
    expires_at: float = Field(description="Unix timestamp (seconds) when access_token expires.")

    def is_expired(self, leeway_seconds: float = 60.0, now: float | None = None) -> bool:
        """Return True if the access token is expired or within leeway of expiring."""
        current = now if now is not None else datetime.now(UTC).timestamp()
        return current >= (self.expires_at - leeway_seconds)

    def redacted_summary(self) -> str:
        """Return a safe non-secret summary for logging/CLI output."""
        has_refresh = "yes" if self.refresh_token else "no"
        expires_dt = datetime.fromtimestamp(self.expires_at, tz=UTC).isoformat()
        return f"TokenData(expires_at={expires_dt}, has_refresh_token={has_refresh})"
