"""Typed Spotify Web API wrapper (sole owner of Spotify API calls)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from src.spotify.errors import NoActiveDeviceError, NotFoundError, RestrictionViolatedError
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
    Track,
)

DEV_MODE_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50
MAX_LIBRARY_BATCH_SIZE = 40
MAX_PLAYLIST_BATCH_SIZE = 100

MappingLike = dict[str, Any]


def _chunked[ItemT](items: Sequence[ItemT], size: int) -> list[Sequence[ItemT]]:
    return [items[idx : idx + size] for idx in range(0, len(items), size)]


def _external_url(raw: MappingLike) -> str | None:
    urls = raw.get("external_urls")
    if isinstance(urls, dict):
        val = urls.get("spotify")
        return str(val) if val else None
    return None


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


def _parse_episode(raw: MappingLike) -> Episode:
    raw_show = raw.get("show")
    show_name = (
        str(raw_show["name"]) if isinstance(raw_show, dict) and raw_show.get("name") else None
    )
    duration = raw.get("duration_ms")
    return Episode(
        id=str(raw.get("id", "")),
        uri=str(raw.get("uri", "")),
        name=str(raw.get("name", "")),
        show_name=show_name,
        duration_ms=int(duration) if isinstance(duration, int) else 0,
        external_url=_external_url(raw),
    )


def _parse_media_item(
    raw: MappingLike,
    *,
    added_at: str | None = None,
    is_local: bool = False,
) -> PlaylistItem:
    item_type = str(raw.get("type", "")).lower()
    if item_type == "episode" or (not item_type and "show" in raw):
        return PlaylistItem(
            item_type="episode",
            episode=_parse_episode(raw),
            added_at=added_at,
            is_local=is_local,
        )
    if item_type == "track" or (not item_type and ("artists" in raw or "album" in raw)):
        track = _parse_track(raw)
        return PlaylistItem(
            item_type="track",
            track=track,
            added_at=added_at,
            is_local=is_local or track.is_local,
        )
    return PlaylistItem(item_type="unknown", added_at=added_at, is_local=is_local)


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


def _optional_int(value: object) -> int | None:
    return int(value) if isinstance(value, int) else None


def _build_page[ItemT](
    data: object,
    items: list[ItemT],
    *,
    requested_limit: int,
    requested_offset: int = 0,
) -> Page[ItemT]:
    if not isinstance(data, dict):
        return Page(items=tuple(items), limit=requested_limit, offset=requested_offset)
    next_url = str(data["next"]) if data.get("next") else None
    total = _optional_int(data.get("total"))
    limit = _optional_int(data.get("limit"))
    offset = _optional_int(data.get("offset"))
    return Page(
        items=tuple(items),
        total=total,
        limit=limit if limit is not None else requested_limit,
        offset=offset if offset is not None else requested_offset,
        has_next=bool(next_url),
        next_url=next_url,
    )


def _normalize_item_uri(id_or_uri: str, *, default_type: str = "track") -> str:
    value = id_or_uri.strip()
    if value.startswith("spotify:"):
        return value
    return f"spotify:{default_type}:{value}"


def _state_matches_device(state: PlaybackState | None, device_id: str | None) -> bool:
    if state is None:
        return False
    if device_id is None:
        return True
    return state.device is not None and state.device.id == device_id


class SpotifyClient:
    """High-level typed wrapper around the Spotify Web API."""

    def __init__(
        self,
        http: SpotifyHttpClient,
        *,
        enforce_search_cap: bool = True,
    ) -> None:
        """Create a typed Spotify client.

        Args:
            http: Authenticated HTTP transport wrapper.
            enforce_search_cap: When True (default, for Development Mode), clamp
                `search(..., limit=...)` to 10 results per type. Set False to allow
                up to Spotify's standard 50-item cap.
        """
        self._http = http
        self._enforce_search_cap = enforce_search_cap

    @property
    def enforce_search_cap(self) -> bool:
        """Whether search limits are clamped to Spotify's Development Mode cap (10)."""
        return self._enforce_search_cap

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

    def transfer_playback(self, device_id: str, *, play: bool = False) -> None:
        """Transfer playback to the specified Spotify Connect device."""
        cleaned_id = device_id.strip()
        if not cleaned_id:
            raise ValueError("device_id must not be empty.")
        self._http.request(
            "PUT",
            "/me/player",
            json_body={"device_ids": [cleaned_id], "play": bool(play)},
        )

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
        return PlaybackState(
            is_playing=bool(data.get("is_playing", False)),
            device=_parse_device(raw_device) if isinstance(raw_device, dict) else None,
            track=track,
            progress_ms=_optional_int(data.get("progress_ms")),
            shuffle_state=bool(data.get("shuffle_state", False)),
            repeat_state=str(data.get("repeat_state", "off")),
            timestamp_ms=_optional_int(data.get("timestamp")),
        )

    def get_queue(self) -> QueueState:
        """Read the user's currently playing item and upcoming playback queue."""
        data = self._http.request("GET", "/me/player/queue")
        if not isinstance(data, dict):
            return QueueState()
        raw_current = data.get("currently_playing")
        current = _parse_media_item(raw_current) if isinstance(raw_current, dict) else None
        raw_queue = data.get("queue")
        queue_items = (
            tuple(_parse_media_item(entry) for entry in raw_queue if isinstance(entry, dict))
            if isinstance(raw_queue, list)
            else ()
        )
        return QueueState(currently_playing=current, queue=queue_items)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        *,
        types: Sequence[SearchType] = ("track",),
        limit: int = DEV_MODE_SEARCH_LIMIT,
        offset: int = 0,
        enforce_dev_cap: bool | None = None,
    ) -> SearchResult:
        """Search the Spotify catalog with pagination totals and optional Dev Mode cap."""
        cleaned_query = query.strip()
        if not cleaned_query:
            return SearchResult()
        if not types:
            raise ValueError("At least one search type is required.")

        use_cap = self._enforce_search_cap if enforce_dev_cap is None else enforce_dev_cap
        max_limit = DEV_MODE_SEARCH_LIMIT if use_cap else MAX_SEARCH_LIMIT
        limit_capped = limit > max_limit
        clamped_limit = max(1, min(limit, max_limit))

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
            return SearchResult(limit_capped=limit_capped)

        def _extract_section(section: str) -> tuple[list[MappingLike], int | None]:
            container = data.get(section)
            if not isinstance(container, dict):
                return [], None
            total = _optional_int(container.get("total"))
            items = container.get("items")
            if not isinstance(items, list):
                return [], total
            return [item for item in items if isinstance(item, dict)], total

        tracks_raw, tracks_total = _extract_section("tracks")
        artists_raw, artists_total = _extract_section("artists")
        albums_raw, albums_total = _extract_section("albums")
        playlists_raw, playlists_total = _extract_section("playlists")

        return SearchResult(
            tracks=tuple(_parse_track(x) for x in tracks_raw),
            artists=tuple(_parse_artist(x) for x in artists_raw),
            albums=tuple(_parse_album(x) for x in albums_raw),
            playlists=tuple(_parse_playlist(x) for x in playlists_raw),
            tracks_total=tracks_total,
            artists_total=artists_total,
            albums_total=albums_total,
            playlists_total=playlists_total,
            limit_capped=limit_capped,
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
            body["uris"] = [_normalize_item_uri(u) for u in uris]
        elif context_uri:
            body["context_uri"] = context_uri
        if offset_position is not None:
            body["offset"] = {"position": max(0, offset_position)}
        if position_ms is not None:
            body["position_ms"] = max(0, position_ms)
        params = {"device_id": device_id} if device_id else None
        self._http.request("PUT", "/me/player/play", params=params, json_body=body or None)

    def resume(self, *, device_id: str | None = None) -> bool:
        """Idempotently resume playback.

        Returns:
            True if a resume command was sent, False if already playing (no-op success).
        """
        state = self.get_playback_state()
        if _state_matches_device(state, device_id) and state is not None and state.is_playing:
            return False

        params = {"device_id": device_id} if device_id else None
        try:
            self._http.request("PUT", "/me/player/play", params=params)
        except RestrictionViolatedError:
            after = self.get_playback_state()
            if _state_matches_device(after, device_id) and after is not None and after.is_playing:
                return False
            raise
        return True

    def pause(self, *, device_id: str | None = None) -> bool:
        """Idempotently pause playback.

        Returns:
            True if a pause command was sent, False if already paused (no-op success).
        """
        state = self.get_playback_state()
        if _state_matches_device(state, device_id) and state is not None and not state.is_playing:
            return False

        params = {"device_id": device_id} if device_id else None
        try:
            self._http.request("PUT", "/me/player/pause", params=params)
        except RestrictionViolatedError:
            after = self.get_playback_state()
            if (
                _state_matches_device(after, device_id)
                and after is not None
                and not after.is_playing
            ):
                return False
            raise
        return True

    def next_track(self, *, device_id: str | None = None) -> None:
        """Skip to the next track."""
        params = {"device_id": device_id} if device_id else None
        self._http.request("POST", "/me/player/next", params=params)

    def previous_track(
        self,
        *,
        device_id: str | None = None,
        restart_if_restricted: bool = False,
    ) -> None:
        """Skip to the previous track (or restart current track per Spotify's rule).

        Decision: When there is no previous track / history and Spotify returns
        `RestrictionViolatedError`, the default behavior is to raise it so callers
        can report honestly ("no previous track"). Pass `restart_if_restricted=True`
        to seek back to `0:00` instead.
        """
        params = {"device_id": device_id} if device_id else None
        try:
            self._http.request("POST", "/me/player/previous", params=params)
        except RestrictionViolatedError:
            if not restart_if_restricted:
                raise
            seek_params: dict[str, Any] = {"position_ms": 0}
            if device_id:
                seek_params["device_id"] = device_id
            self._http.request("PUT", "/me/player/seek", params=seek_params)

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
        uri = _normalize_item_uri(track_id_or_uri)
        params: dict[str, Any] = {"uri": uri}
        if device_id:
            params["device_id"] = device_id
        self._http.request("POST", "/me/player/queue", params=params)
        return uri

    # ------------------------------------------------------------------
    # Library (Feb 2026 unified /me/library endpoints, chunked at 40 URIs)
    # ------------------------------------------------------------------

    def like_items(self, ids_or_uris: Sequence[str]) -> list[str]:
        """Save (like) one or more items to the user's library (batched in chunks of 40)."""
        normalized = [_normalize_item_uri(u) for u in ids_or_uris]
        for chunk in _chunked(normalized, MAX_LIBRARY_BATCH_SIZE):
            self._http.request("PUT", "/me/library", params={"uris": ",".join(chunk)})
        return normalized

    def unlike_items(self, ids_or_uris: Sequence[str]) -> list[str]:
        """Remove (unlike) one or more items from the user's library (batched in chunks of 40)."""
        normalized = [_normalize_item_uri(u) for u in ids_or_uris]
        for chunk in _chunked(normalized, MAX_LIBRARY_BATCH_SIZE):
            self._http.request("DELETE", "/me/library", params={"uris": ",".join(chunk)})
        return normalized

    def are_items_liked(self, ids_or_uris: Sequence[str]) -> dict[str, bool]:
        """Check whether items are saved in the user's library (batched in chunks of 40)."""
        normalized = [_normalize_item_uri(u) for u in ids_or_uris]
        results: dict[str, bool] = {}
        for chunk in _chunked(normalized, MAX_LIBRARY_BATCH_SIZE):
            data = self._http.request(
                "GET",
                "/me/library/contains",
                params={"uris": ",".join(chunk)},
            )
            flags = data if isinstance(data, list) else []
            for idx, uri in enumerate(chunk):
                results[uri] = bool(flags[idx]) if idx < len(flags) else False
        return results

    def like_track(self, track_id_or_uri: str) -> str:
        """Save (like) a single track in the user's library via PUT /me/library."""
        return self.like_items([track_id_or_uri])[0]

    def unlike_track(self, track_id_or_uri: str) -> str:
        """Remove (unlike) a single track from the user's library via DELETE /me/library."""
        return self.unlike_items([track_id_or_uri])[0]

    def is_track_liked(self, track_id_or_uri: str) -> bool:
        """Check whether a single track is saved via GET /me/library/contains."""
        uri = _normalize_item_uri(track_id_or_uri)
        return self.are_items_liked([uri]).get(uri, False)

    # ------------------------------------------------------------------
    # Playlists (Feb 2026 /me/playlists and /playlists/{id}/items, chunked at 100)
    # ------------------------------------------------------------------

    def list_playlists(self, *, limit: int = 20, offset: int = 0) -> Page[Playlist]:
        """List playlists owned or followed by the current user with pagination totals."""
        clamped_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        data = self._http.request(
            "GET",
            "/me/playlists",
            params={"limit": clamped_limit, "offset": safe_offset},
        )
        raw_items = data.get("items") if isinstance(data, dict) else None
        playlists = (
            [_parse_playlist(p) for p in raw_items if isinstance(p, dict)]
            if isinstance(raw_items, list)
            else []
        )
        return _build_page(
            data, playlists, requested_limit=clamped_limit, requested_offset=safe_offset
        )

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
    ) -> Page[PlaylistItem]:
        """Read typed items (track/episode/unknown) from an owned or collaborative playlist."""
        clamped_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        data = self._http.request(
            "GET",
            f"/playlists/{playlist_id}/items",
            params={"limit": clamped_limit, "offset": safe_offset},
        )
        raw_items = data.get("items") if isinstance(data, dict) else None
        parsed_items: list[PlaylistItem] = []
        if isinstance(raw_items, list):
            for entry in raw_items:
                if not isinstance(entry, dict):
                    continue
                # Feb 2026 responses may nest the object under "item" or legacy "track".
                raw_media = entry.get("item") or entry.get("track")
                if not isinstance(raw_media, dict):
                    continue
                added_at = str(entry["added_at"]) if entry.get("added_at") else None
                is_local = bool(entry.get("is_local", False))
                parsed_items.append(
                    _parse_media_item(raw_media, added_at=added_at, is_local=is_local)
                )
        return _build_page(
            data,
            parsed_items,
            requested_limit=clamped_limit,
            requested_offset=safe_offset,
        )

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
        """Add item URIs to a playlist (batched in chunks of 100)."""
        if not track_uris:
            return None
        normalized = [_normalize_item_uri(u) for u in track_uris]
        latest_snapshot: str | None = None
        next_pos = max(0, position) if position is not None else None
        for chunk in _chunked(normalized, MAX_PLAYLIST_BATCH_SIZE):
            body: dict[str, Any] = {"uris": list(chunk)}
            if next_pos is not None:
                body["position"] = next_pos
                next_pos += len(chunk)
            data = self._http.request("POST", f"/playlists/{playlist_id}/items", json_body=body)
            if isinstance(data, dict) and data.get("snapshot_id"):
                latest_snapshot = str(data["snapshot_id"])
        return latest_snapshot

    def remove_from_playlist(
        self,
        playlist_id: str,
        track_uris: Sequence[str],
        *,
        snapshot_id: str | None = None,
    ) -> str | None:
        """Remove item URIs from a playlist (batched in chunks of 100)."""
        if not track_uris:
            return None
        normalized = [_normalize_item_uri(u) for u in track_uris]
        current_snapshot = snapshot_id
        for chunk in _chunked(normalized, MAX_PLAYLIST_BATCH_SIZE):
            body: dict[str, Any] = {"items": [{"uri": uri} for uri in chunk]}
            if current_snapshot:
                body["snapshot_id"] = current_snapshot
            data = self._http.request("DELETE", f"/playlists/{playlist_id}/items", json_body=body)
            if isinstance(data, dict) and data.get("snapshot_id"):
                current_snapshot = str(data["snapshot_id"])
        return current_snapshot

    # ------------------------------------------------------------------
    # Taste / history
    # ------------------------------------------------------------------

    def get_top_tracks(
        self,
        *,
        time_range: TimeRange = "medium_term",
        limit: int = 20,
        offset: int = 0,
    ) -> Page[Track]:
        """Get the current user's top tracks with pagination totals."""
        clamped_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        data = self._http.request(
            "GET",
            "/me/top/tracks",
            params={"time_range": time_range, "limit": clamped_limit, "offset": safe_offset},
        )
        raw_items = data.get("items") if isinstance(data, dict) else None
        tracks = (
            [_parse_track(t) for t in raw_items if isinstance(t, dict)]
            if isinstance(raw_items, list)
            else []
        )
        return _build_page(
            data, tracks, requested_limit=clamped_limit, requested_offset=safe_offset
        )

    def get_top_artists(
        self,
        *,
        time_range: TimeRange = "medium_term",
        limit: int = 20,
        offset: int = 0,
    ) -> Page[Artist]:
        """Get the current user's top artists with pagination totals."""
        clamped_limit = max(1, min(limit, 50))
        safe_offset = max(0, offset)
        data = self._http.request(
            "GET",
            "/me/top/artists",
            params={"time_range": time_range, "limit": clamped_limit, "offset": safe_offset},
        )
        raw_items = data.get("items") if isinstance(data, dict) else None
        artists = (
            [_parse_artist(a) for a in raw_items if isinstance(a, dict)]
            if isinstance(raw_items, list)
            else []
        )
        return _build_page(
            data, artists, requested_limit=clamped_limit, requested_offset=safe_offset
        )

    def get_recently_played(self, *, limit: int = 20) -> Page[RecentlyPlayedItem]:
        """Get the user's recently played tracks (cursor-paginated)."""
        clamped_limit = max(1, min(limit, 50))
        data = self._http.request(
            "GET",
            "/me/player/recently-played",
            params={"limit": clamped_limit},
        )
        raw_items = data.get("items") if isinstance(data, dict) else None
        result: list[RecentlyPlayedItem] = []
        if isinstance(raw_items, list):
            for entry in raw_items:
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
        return _build_page(data, result, requested_limit=clamped_limit, requested_offset=0)
