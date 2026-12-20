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
    ServerError,
    SpotifyError,
    UnauthorizedError,
)
from src.spotify.http import SpotifyHttpClient
from src.spotify.models import (
    Album,
    Artist,
    Device,
    PlaybackState,
    Playlist,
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
    "ForbiddenError",
    "InMemoryTokenStore",
    "KeyringTokenStore",
    "NetworkError",
    "NoActiveDeviceError",
    "NotFoundError",
    "PlaybackState",
    "Playlist",
    "PremiumRequiredError",
    "QuotaExceededError",
    "RateLimitError",
    "RecentlyPlayedItem",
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
