"""Typed Spotify Web API wrapper (sole owner of Spotify API calls)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from src.spotify.errors import NoActiveDeviceError, NotFoundError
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
    Track,
)

MAX_SEARCH_LIMIT = 10


def _external_url(raw: MappingLike) -> str | None:
    urls = raw.get("external_urls")
    if isinstance(urls, dict):
        val = urls.get("spotify")
        return str(val) if val else None
    return None


MappingLike = dict[str, Any]


def _parse_artist(raw: MappingLike) -> Artist:
    raw_genres = raw.get("genres")
    genres = tuple(str(g) for g in raw_genres) if isinstance(raw_genres, list) else ()
    return Artist(
        id=str(raw.get("id", "")),
        uri=str(raw.get("uri", "")),
        name=str(raw.get("name", "")),
        genres=genres,
        external_url=_external_url(raw),
    )


def _parse_album(raw: MappingLike) -> Album:
    raw_artists = raw.get("artists")
    artists = (
        tuple(_parse_artist(a) for a in raw_artists if isinstance(a, dict))
        if isinstance(raw_artists, list)
        else ()
    )
    total = raw.get("total_tracks")
    return Album(
        id=str(raw.get("id", "")),
        uri=str(raw.get("uri", "")),
        name=str(raw.get("name", "")),
        artists=artists,
        release_date=str(raw["release_date"]) if raw.get("release_date") else None,
        total_tracks=int(total) if isinstance(total, int) else None,
        external_url=_external_url(raw),
    )


def _parse_track(raw: MappingLike) -> Track:
    raw_artists = raw.get("artists")
    artists = (
        tuple(_parse_artist(a) for a in raw_artists if isinstance(a, dict))
        if isinstance(raw_artists, list)
        else ()
    )
    raw_album = raw.get("album")
    album = _parse_album(raw_album) if isinstance(raw_album, dict) else None
    duration = raw.get("duration_ms")
    return Track(
        id=str(raw.get("id", "")),
        uri=str(raw.get("uri", "")),
        name=str(raw.get("name", "")),
        artists=artists,
        album=album,
        duration_ms=int(duration) if isinstance(duration, int) else 0,
        explicit=bool(raw.get("explicit", False)),
        is_local=bool(raw.get("is_local", False)),
        external_url=_external_url(raw),
    )


def _parse_playlist(raw: MappingLike) -> Playlist:
    owner = raw.get("owner")
    owner_id = str(owner["id"]) if isinstance(owner, dict) and owner.get("id") else None
    owner_name = (
        str(owner["display_name"])
        if isinstance(owner, dict) and owner.get("display_name")
        else None
    )
    # Feb 2026 responses may use "items" instead of "tracks" for the count object.
    items_obj = raw.get("items") or raw.get("tracks")
    total_items = (
        int(items_obj["total"])
        if isinstance(items_obj, dict) and isinstance(items_obj.get("total"), int)
        else None
    )
    public = raw.get("public")
    return Playlist(
        id=str(raw.get("id", "")),
        uri=str(raw.get("uri", "")),
        name=str(raw.get("name", "")),
        description=str(raw.get("description") or ""),
        owner_id=owner_id,
        owner_name=owner_name,
        collaborative=bool(raw.get("collaborative", False)),
        public=bool(public) if isinstance(public, bool) else None,
        total_items=total_items,
        snapshot_id=str(raw["snapshot_id"]) if raw.get("snapshot_id") else None,
        external_url=_external_url(raw),
    )


def _parse_device(raw: MappingLike) -> Device:
    vol = raw.get("volume_percent")
    return Device(
        id=str(raw["id"]) if raw.get("id") else None,
        name=str(raw.get("name", "Unknown device")),
        type=str(raw.get("type", "Unknown")),
        is_active=bool(raw.get("is_active", False)),
        is_private_session=bool(raw.get("is_private_session", False)),
        is_restricted=bool(raw.get("is_restricted", False)),
        volume_percent=int(vol) if isinstance(vol, int) else None,
        supports_volume=bool(raw.get("supports_volume", True)),
    )


def _normalize_track_uri(track_id_or_uri: str) -> str:
    value = track_id_or_uri.strip()
    if value.startswith("spotify:"):
        return value
    return f"spotify:track:{value}"


class SpotifyClient:
    """High-level typed wrapper around the Spotify Web API."""

    def __init__(self, http: SpotifyHttpClient) -> None:
        self._http = http

    def close(self) -> None:
        """Close the underlying HTTP transport."""
        self._http.close()

    # ------------------------------------------------------------------
    # Devices & playback state
    # ------------------------------------------------------------------

    def get_devices(self) -> list[Device]:
        """List available Spotify Connect playback devices."""
        data = self._http.request("GET", "/me/player/devices")
        if not isinstance(data, dict):
            return []
        raw_devices = data.get("devices")
        if not isinstance(raw_devices, list):
            return []
        return [_parse_device(d) for d in raw_devices if isinstance(d, dict)]

    def select_device(self, preferred_device_id: str | None = None) -> Device:
        """Choose the active device, else preferred fallback, else raise NoActiveDeviceError."""
        devices = self.get_devices()
        usable = [d for d in devices if not d.is_restricted and d.id]

        active = next((d for d in usable if d.is_active), None)
        if active is not None:
            return active

        if preferred_device_id:
            preferred = next((d for d in usable if d.id == preferred_device_id), None)
            if preferred is not None:
                return preferred

        names = tuple(f"{d.name} ({d.type})" for d in usable)
        if usable:
            raise NoActiveDeviceError(
                "No active Spotify device right now. Start playback once on a device "
                "or specify a preferred device ID.",
                available_devices=names,
            )
        raise NoActiveDeviceError()

    def get_playback_state(self) -> PlaybackState | None:
        """Return current playback state, or None if Spotify reports nothing active (204)."""
        data = self._http.request("GET", "/me/player")
        if not isinstance(data, dict):
            return None
        raw_device = data.get("device")
        raw_item = data.get("item")
        track = (
            _parse_track(raw_item)
            if isinstance(raw_item, dict) and raw_item.get("type", "track") == "track"
            else None
        )
        progress = data.get("progress_ms")
        ts = data.get("timestamp")
        return PlaybackState(
            is_playing=bool(data.get("is_playing", False)),
            device=_parse_device(raw_device) if isinstance(raw_device, dict) else None,
            track=track,
            progress_ms=int(progress) if isinstance(progress, int) else None,
            shuffle_state=bool(data.get("shuffle_state", False)),
            repeat_state=str(data.get("repeat_state", "off")),
            timestamp_ms=int(ts) if isinstance(ts, int) else None,
        )

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        types: Sequence[SearchType] = ("track",),
        limit: int = MAX_SEARCH_LIMIT,
        offset: int = 0,
    ) -> SearchResult:
        """Search the Spotify catalog (limit clamped to 1..10 for Development Mode)."""
        cleaned_query = query.strip()
        if not cleaned_query:
            return SearchResult()
        if not types:
            raise ValueError("At least one search type is required.")
        clamped_limit = max(1, min(limit, MAX_SEARCH_LIMIT))
        data = self._http.request(
            "GET",
            "/search",
            params={
                "q": cleaned_query,
                "type": ",".join(types),
                "limit": clamped_limit,
                "offset": max(0, offset),
            },
        )
        if not isinstance(data, dict):
            return SearchResult()

        def _extract_items(section: str) -> list[MappingLike]:
            container = data.get(section)
            if not isinstance(container, dict):
                return []
            items = container.get("items")
            if not isinstance(items, list):
                return []
            return [item for item in items if isinstance(item, dict)]

        return SearchResult(
            tracks=tuple(_parse_track(x) for x in _extract_items("tracks")),
            artists=tuple(_parse_artist(x) for x in _extract_items("artists")),
            albums=tuple(_parse_album(x) for x in _extract_items("albums")),
            playlists=tuple(_parse_playlist(x) for x in _extract_items("playlists")),
        )

    # ------------------------------------------------------------------
    # Playback control (requires Premium + active/target device)
    # ------------------------------------------------------------------

    def play(
        self,
        *,
        uris: Sequence[str] | None = None,
        context_uri: str | None = None,
        device_id: str | None = None,
        offset_position: int | None = None,
        position_ms: int | None = None,
    ) -> None:
        """Start playback of track URI(s) or an album/artist/playlist context URI."""
        if uris and context_uri:
            raise ValueError("Pass either uris or context_uri, not both.")
        body: dict[str, Any] = {}
        if uris:
            body["uris"] = [_normalize_track_uri(u) for u in uris]
        elif context_uri:
            body["context_uri"] = context_uri
        if offset_position is not None:
            body["offset"] = {"position": max(0, offset_position)}
        if position_ms is not None:
            body["position_ms"] = max(0, position_ms)
        params = {"device_id": device_id} if device_id else None
        self._http.request("PUT", "/me/player/play", params=params, json_body=body or None)

    def resume(self, *, device_id: str | None = None) -> None:
        """Resume current playback on the active or specified device."""
        params = {"device_id": device_id} if device_id else None
        self._http.request("PUT", "/me/player/play", params=params)

    def pause(self, *, device_id: str | None = None) -> None:
        """Pause playback on the active or specified device."""
        params = {"device_id": device_id} if device_id else None
        self._http.request("PUT", "/me/player/pause", params=params)

    def next_track(self, *, device_id: str | None = None) -> None:
        """Skip to the next track."""
        params = {"device_id": device_id} if device_id else None
        self._http.request("POST", "/me/player/next", params=params)

    def previous_track(self, *, device_id: str | None = None) -> None:
        """Skip back to the previous track."""
        params = {"device_id": device_id} if device_id else None
        self._http.request("POST", "/me/player/previous", params=params)

    def set_volume(self, volume_percent: int, *, device_id: str | None = None) -> int:
        """Set playback volume (clamped to 0..100) and return the applied value."""
        clamped = max(0, min(100, int(volume_percent)))
        params: dict[str, Any] = {"volume_percent": clamped}
        if device_id:
            params["device_id"] = device_id
        self._http.request("PUT", "/me/player/volume", params=params)
        return clamped

    def set_shuffle(self, enabled: bool, *, device_id: str | None = None) -> bool:
        """Enable or disable playback shuffle and return the applied state."""
        params: dict[str, Any] = {"state": str(bool(enabled)).lower()}
        if device_id:
            params["device_id"] = device_id
        self._http.request("PUT", "/me/player/shuffle", params=params)
        return bool(enabled)

    def queue_add(self, track_id_or_uri: str, *, device_id: str | None = None) -> str:
        """Add a track or episode URI to the end of the user's playback queue."""
        uri = _normalize_track_uri(track_id_or_uri)
        params: dict[str, Any] = {"uri": uri}
        if device_id:
            params["device_id"] = device_id
        self._http.request("POST", "/me/player/queue", params=params)
        return uri

    # ------------------------------------------------------------------
    # Library (Feb 2026 unified /me/library endpoints — VERIFY live)
    # ------------------------------------------------------------------

    def like_track(self, track_id_or_uri: str) -> str:
        """Save (like) a track in the user's library via PUT /me/library."""
        uri = _normalize_track_uri(track_id_or_uri)
        self._http.request("PUT", "/me/library", params={"uris": uri})
        return uri

    def unlike_track(self, track_id_or_uri: str) -> str:
        """Remove (unlike) a track from the user's library via DELETE /me/library."""
        uri = _normalize_track_uri(track_id_or_uri)
        self._http.request("DELETE", "/me/library", params={"uris": uri})
        return uri

    def is_track_liked(self, track_id_or_uri: str) -> bool:
        """Check whether a track is saved in the user's library via GET /me/library/contains."""
        uri = _normalize_track_uri(track_id_or_uri)
        data = self._http.request("GET", "/me/library/contains", params={"uris": uri})
        if isinstance(data, list) and data:
            return bool(data[0])
        return False

    # ------------------------------------------------------------------
    # Playlists (Feb 2026 /me/playlists and /playlists/{id}/items)
    # ------------------------------------------------------------------

    def list_playlists(self, *, limit: int = 20, offset: int = 0) -> list[Playlist]:
        """List playlists owned or followed by the current user."""
        clamped_limit = max(1, min(limit, 50))
        data = self._http.request(
            "GET",
            "/me/playlists",
            params={"limit": clamped_limit, "offset": max(0, offset)},
        )
        if not isinstance(data, dict):
            return []
        items = data.get("items")
        if not isinstance(items, list):
            return []
        return [_parse_playlist(p) for p in items if isinstance(p, dict)]

    def get_playlist(self, playlist_id: str) -> Playlist:
        """Fetch metadata for a single playlist."""
        data = self._http.request("GET", f"/playlists/{playlist_id}")
        if not isinstance(data, dict):
            raise NotFoundError(f"Playlist '{playlist_id}' could not be read.")
        return _parse_playlist(data)

    def get_playlist_items(
        self,
        playlist_id: str,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Track]:
        """Read tracks from an owned or collaborative playlist."""
        clamped_limit = max(1, min(limit, 100))
        data = self._http.request(
            "GET",
            f"/playlists/{playlist_id}/items",
            params={"limit": clamped_limit, "offset": max(0, offset)},
        )
        if not isinstance(data, dict):
            return []
        raw_items = data.get("items")
        if not isinstance(raw_items, list):
            return []
        tracks: list[Track] = []
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            # Feb 2026 responses may nest the object under "item" or legacy "track".
            raw_track = entry.get("item") or entry.get("track")
            if isinstance(raw_track, dict) and raw_track.get("type", "track") == "track":
                tracks.append(_parse_track(raw_track))
        return tracks

    def create_playlist(
        self,
        name: str,
        *,
        description: str = "",
        public: bool = False,
    ) -> Playlist:
        """Create a new playlist for the current user via POST /me/playlists."""
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("Playlist name must not be empty.")
        data = self._http.request(
            "POST",
            "/me/playlists",
            json_body={
                "name": cleaned_name,
                "description": description,
                "public": public,
            },
        )
        if not isinstance(data, dict):
            raise RuntimeError("Spotify returned an empty response when creating the playlist.")
        return _parse_playlist(data)

    def add_to_playlist(
        self,
        playlist_id: str,
        track_uris: Sequence[str],
        *,
        position: int | None = None,
    ) -> str | None:
        """Add track URIs to a playlist; returns the updated snapshot_id if provided."""
        if not track_uris:
            return None
        body: dict[str, Any] = {"uris": [_normalize_track_uri(u) for u in track_uris]}
        if position is not None:
            body["position"] = max(0, position)
        data = self._http.request("POST", f"/playlists/{playlist_id}/items", json_body=body)
        if isinstance(data, dict) and data.get("snapshot_id"):
            return str(data["snapshot_id"])
        return None

    def remove_from_playlist(
        self,
        playlist_id: str,
        track_uris: Sequence[str],
        *,
        snapshot_id: str | None = None,
    ) -> str | None:
        """Remove track URIs from a playlist; returns the updated snapshot_id if provided."""
        if not track_uris:
            return None
        body: dict[str, Any] = {
            "items": [{"uri": _normalize_track_uri(u)} for u in track_uris],
        }
        if snapshot_id:
            body["snapshot_id"] = snapshot_id
        data = self._http.request("DELETE", f"/playlists/{playlist_id}/items", json_body=body)
        if isinstance(data, dict) and data.get("snapshot_id"):
            return str(data["snapshot_id"])
        return None

    # ------------------------------------------------------------------
    # Taste / history
    # ------------------------------------------------------------------

    def get_top_tracks(
        self,
        *,
        time_range: TimeRange = "medium_term",
        limit: int = 20,
        offset: int = 0,
    ) -> list[Track]:
        """Get the current user's top tracks."""
        clamped_limit = max(1, min(limit, 50))
        data = self._http.request(
            "GET",
            "/me/top/tracks",
            params={"time_range": time_range, "limit": clamped_limit, "offset": max(0, offset)},
        )
        if not isinstance(data, dict):
            return []
        items = data.get("items")
        if not isinstance(items, list):
            return []
        return [_parse_track(t) for t in items if isinstance(t, dict)]

    def get_top_artists(
        self,
        *,
        time_range: TimeRange = "medium_term",
        limit: int = 20,
        offset: int = 0,
    ) -> list[Artist]:
        """Get the current user's top artists."""
        clamped_limit = max(1, min(limit, 50))
        data = self._http.request(
            "GET",
            "/me/top/artists",
            params={"time_range": time_range, "limit": clamped_limit, "offset": max(0, offset)},
        )
        if not isinstance(data, dict):
            return []
        items = data.get("items")
        if not isinstance(items, list):
            return []
        return [_parse_artist(a) for a in items if isinstance(a, dict)]

    def get_recently_played(self, *, limit: int = 20) -> list[RecentlyPlayedItem]:
        """Get the user's recently played tracks."""
        clamped_limit = max(1, min(limit, 50))
        data = self._http.request(
            "GET",
            "/me/player/recently-played",
            params={"limit": clamped_limit},
        )
        if not isinstance(data, dict):
            return []
        items = data.get("items")
        if not isinstance(items, list):
            return []
        result: list[RecentlyPlayedItem] = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            raw_track = entry.get("track")
            if isinstance(raw_track, dict):
                result.append(
                    RecentlyPlayedItem(
                        track=_parse_track(raw_track),
                        played_at=str(entry.get("played_at", "")),
                    )
                )
        return result
