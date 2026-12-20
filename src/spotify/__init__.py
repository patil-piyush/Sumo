"""Public interface for Sumo's Spotify control layer."""

from src.spotify.auth import SpotifyAuth
from src.spotify.client import SpotifyClient
from src.spotify.errors import (
    ForbiddenError,
    NetworkError,
    NoActiveDeviceError,
    NotFoundError,
    PremiumRequiredError,
    QuotaExceededError,
    RateLimitError,
    RestrictionViolatedError,
    ServerError,
    SpotifyError,
    UnauthorizedError,
)
from src.spotify.http import SpotifyHttpClient
from src.spotify.models import (
    Album,
    Artist,
    Device,
    Episode,
    Page,
    PlaybackState,
    Playlist,
    PlaylistItem,
    QueueState,
    RecentlyPlayedItem,
    SearchResult,
    SearchType,
    TimeRange,
    TokenData,
    Track,
)
from src.spotify.scopes import DEFAULT_SCOPES
from src.spotify.token_store import InMemoryTokenStore, KeyringTokenStore, TokenStore

__all__ = [
    "DEFAULT_SCOPES",
    "Album",
    "Artist",
    "Device",
    "Episode",
    "ForbiddenError",
    "InMemoryTokenStore",
    "KeyringTokenStore",
    "NetworkError",
    "NoActiveDeviceError",
    "NotFoundError",
    "Page",
    "PlaybackState",
    "Playlist",
    "PlaylistItem",
    "PremiumRequiredError",
    "QueueState",
    "QuotaExceededError",
    "RateLimitError",
    "RecentlyPlayedItem",
    "RestrictionViolatedError",
    "SearchResult",
    "SearchType",
    "ServerError",
    "SpotifyAuth",
    "SpotifyClient",
    "SpotifyError",
    "SpotifyHttpClient",
    "TimeRange",
    "TokenData",
    "TokenStore",
    "Track",
    "UnauthorizedError",
]
