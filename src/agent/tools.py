"""Thin typed tool wrappers over the locked Phase 1 SpotifyClient."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.providers.models import ToolDefinition
from src.spotify import (
    PlaylistItem,
    SpotifyClient,
    SpotifyError,
)


class ToolResult(BaseModel):
    """Structured tool return contract (never throws raw API errors to the agent)."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    ok: bool
    tool_name: str
    data: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    message: str


def _error_result(tool_name: str, exc: SpotifyError) -> ToolResult:
    """Map any Phase 1 SpotifyError to a clean, user-safe ToolResult."""
    data: dict[str, Any] = {}
    message = exc.message
    reason = getattr(exc, "restriction_reason", None)
    if reason:
        data["restriction_reason"] = reason
    if exc.code == "restriction_violated":
        detail = f" ({reason})" if reason else ""
        message = f"Spotify can't perform that action in the current playback state{detail}."
    available = getattr(exc, "available_devices", ())
    if available:
        data["available_devices"] = list(available)
    if exc.retry_after is not None:
        data["retry_after_seconds"] = exc.retry_after
    return ToolResult(
        ok=False,
        tool_name=tool_name,
        data=data,
        error_code=exc.code,
        message=message,
    )


def _format_playlist_item(item: PlaylistItem) -> dict[str, Any]:
    """Serialize any playlist item type (track, episode, local, unknown) safely."""
    if item.is_local:
        name = item.track.name if item.track else "Local file"
        return {
            "item_type": "local",
            "name": name,
            "uri": item.track.uri if item.track else None,
            "added_at": item.added_at,
        }
    if item.item_type == "track" and item.track is not None:
        return {
            "item_type": "track",
            "id": item.track.id,
            "uri": item.track.uri,
            "name": item.track.name,
            "artists": [a.name for a in item.track.artists],
            "album": item.track.album.name if item.track.album else None,
            "added_at": item.added_at,
        }
    if item.item_type == "episode" and item.episode is not None:
        return {
            "item_type": "episode",
            "id": item.episode.id,
            "uri": item.episode.uri,
            "name": item.episode.name,
            "show": item.episode.show_name,
            "added_at": item.added_at,
        }
    return {
        "item_type": "unknown",
        "added_at": item.added_at,
    }


def _compute_confidence(
    query: str,
    title: str,
    artists: list[str],
    artist_hint: str,
    *,
    album_name: str | None = None,
) -> str:
    q = query.strip().lower()
    t = title.strip().lower()
    hint = artist_hint.strip().lower()
    hint_matches_artist = any(hint in a.lower() for a in artists) if hint else True
    hint_matches_album = bool(hint and album_name and hint in album_name.lower())
    hint_match = (not hint) or hint_matches_artist or hint_matches_album
    if t == q and hint_match:
        return "high"
    if (q in t or t in q) and hint_match:
        return "medium"
    return "low"


# ------------------------------------------------------------------
# Input schemas (validated before calling SpotifyClient)
# ------------------------------------------------------------------


class SearchMusicInput(BaseModel):
    query: str = Field(min_length=1, description="Song, artist, album, or playlist search text.")
    type: Literal["track", "artist", "album", "playlist"] = Field(
        default="track", description="Catalog item type to search."
    )
    artist_hint: str | None = Field(
        default=None,
        description="Optional artist, movie, or album name to improve ranking/confidence.",
    )
    limit: int = Field(default=5, ge=1, le=10, description="Max matches (Dev Mode cap is 10).")


class PlayInput(BaseModel):
    uri: str | None = Field(
        default=None,
        description="Single Spotify URI (track, album, artist, or playlist).",
    )
    uris: list[str] | None = Field(
        default=None, description="Optional list of track URIs to play in order."
    )
    device_id: str | None = Field(default=None, description="Optional target device ID.")
    offset_position: int | None = Field(default=None, ge=0)
    shuffle: bool | None = Field(
        default=None, description="Optional shuffle flag to apply before/after starting."
    )


class PlaybackControlInput(BaseModel):
    action: Literal["pause", "resume", "next", "previous", "shuffle_on", "shuffle_off"]
    device_id: str | None = Field(default=None, description="Optional target device ID.")
    restart_if_restricted: bool = Field(
        default=False,
        description="For 'previous', seek to 0:00 if Spotify disallows skipping back.",
    )


class SetVolumeInput(BaseModel):
    mode: Literal["absolute", "relative"] = Field(default="absolute")
    value: int = Field(description="0-100 for absolute, or delta (e.g. -10/+10) for relative.")
    device_id: str | None = Field(default=None)


class QueueAddInput(BaseModel):
    uri: str = Field(min_length=1, description="Spotify track URI or ID to add to the queue.")
    device_id: str | None = Field(default=None)


class TrackUriOptionalInput(BaseModel):
    uri: str | None = Field(
        default=None,
        description="Spotify track URI or ID; omit to target the currently playing track.",
    )


class ListPlaylistsInput(BaseModel):
    name_filter: str | None = Field(default=None, description="Optional substring filter on name.")
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0)


class ReadPlaylistInput(BaseModel):
    playlist_id: str = Field(min_length=1)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class PlaylistEditInput(BaseModel):
    playlist_id: str = Field(min_length=1)
    track_uris: list[str] = Field(min_length=1)
    position: int | None = Field(default=None, ge=0)


class PlaylistRemoveInput(BaseModel):
    playlist_id: str = Field(min_length=1)
    track_uris: list[str] = Field(min_length=1)
    snapshot_id: str | None = Field(default=None)


class TransferPlaybackInput(BaseModel):
    device_id: str = Field(min_length=1)
    play: bool = Field(default=False)


class EmptyInput(BaseModel):
    """Schema for parameterless tools."""


ToolHandler = Callable[[dict[str, Any]], ToolResult]


class ToolSpec(BaseModel):
    """Executable tool registration pairing its provider schema and handler."""

    model_config = ConfigDict(arbitrary_types_allowed=True, frozen=True)

    definition: ToolDefinition
    handler: ToolHandler
    errors: tuple[str, ...] = (
        "unauthorized",
        "forbidden",
        "rate_limited",
        "quota_exceeded",
        "server_error",
        "network_error",
    )


def _compact_schema(node: Any) -> Any:
    """Strip verbose Pydantic JSON-schema keys (title, default, null anyOf) to shrink prompts."""
    if isinstance(node, list):
        return [_compact_schema(item) for item in node]
    if not isinstance(node, dict):
        return node
    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if key in {"title", "default"}:
            continue
        if key == "anyOf" and isinstance(value, list):
            non_null = [v for v in value if not (isinstance(v, dict) and v.get("type") == "null")]
            if len(non_null) == 1 and isinstance(non_null[0], dict):
                for nk, nv in _compact_schema(non_null[0]).items():
                    cleaned[nk] = nv
                continue
        cleaned[key] = _compact_schema(value)
    return cleaned


def _def_from_model(name: str, description: str, model: type[BaseModel]) -> ToolDefinition:
    schema = _compact_schema(model.model_json_schema())
    return ToolDefinition(name=name, description=description, parameters=schema)


def _validate[M: BaseModel](
    tool_name: str, model: type[M], raw_args: dict[str, Any]
) -> M | ToolResult:
    try:
        return model.model_validate(raw_args)
    except ValidationError as exc:
        msgs = [e["msg"] for e in exc.errors()]
        return ToolResult(
            ok=False,
            tool_name=tool_name,
            error_code="invalid_arguments",
            message=f"Invalid arguments for '{tool_name}': {'; '.join(msgs)}",
        )


def build_spotify_tools(spotify: SpotifyClient) -> dict[str, ToolSpec]:
    """Construct the Phase 2 tool registry wrapping the locked SpotifyClient."""

    def search_music(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("search_music", SearchMusicInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            res = spotify.search(parsed.query, types=(parsed.type,), limit=parsed.limit)
        except SpotifyError as exc:
            return _error_result("search_music", exc)

        candidates: list[dict[str, Any]] = []
        hint = parsed.artist_hint or ""
        if parsed.type == "track":
            for t in res.tracks:
                artists = [a.name for a in t.artists]
                candidates.append(
                    {
                        "id": t.id,
                        "uri": t.uri,
                        "type": "track",
                        "name": t.name,
                        "artists": artists,
                        "album": t.album.name if t.album else None,
                        "confidence": _compute_confidence(
                            parsed.query,
                            t.name,
                            artists,
                            hint,
                            album_name=t.album.name if t.album else None,
                        ),
                    }
                )
            total = res.tracks_total
        elif parsed.type == "artist":
            for a in res.artists:
                candidates.append(
                    {
                        "id": a.id,
                        "uri": a.uri,
                        "type": "artist",
                        "name": a.name,
                        "confidence": _compute_confidence(parsed.query, a.name, [a.name], hint),
                    }
                )
            total = res.artists_total
        elif parsed.type == "album":
            for al in res.albums:
                artists = [a.name for a in al.artists]
                candidates.append(
                    {
                        "id": al.id,
                        "uri": al.uri,
                        "type": "album",
                        "name": al.name,
                        "artists": artists,
                        "confidence": _compute_confidence(parsed.query, al.name, artists, hint),
                    }
                )
            total = res.albums_total
        else:
            for p in res.playlists:
                candidates.append(
                    {
                        "id": p.id,
                        "uri": p.uri,
                        "type": "playlist",
                        "name": p.name,
                        "owner": p.owner_name,
                        "total_items": p.total_items,
                        "confidence": _compute_confidence(parsed.query, p.name, [], ""),
                    }
                )
            total = res.playlists_total

        if not candidates:
            return ToolResult(
                ok=True,
                tool_name="search_music",
                data={"candidates": [], "total": total or 0, "limit_capped": res.limit_capped},
                message=f"No {parsed.type} matches found for '{parsed.query}'.",
            )
        ambiguous = len(candidates) > 1 and sum(
            1 for c in candidates if c["confidence"] == "high"
        ) not in {1}
        return ToolResult(
            ok=True,
            tool_name="search_music",
            data={
                "candidates": candidates,
                "total": total,
                "ambiguous": ambiguous,
                "limit_capped": res.limit_capped,
            },
            message=f"Found {len(candidates)} {parsed.type} match(es) for '{parsed.query}'.",
        )

    def play(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("play", PlayInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        if not parsed.uri and not parsed.uris:
            return ToolResult(
                ok=False,
                tool_name="play",
                error_code="invalid_arguments",
                message="Provide either a Spotify URI or a list of track URIs to play.",
            )
        try:
            is_context = bool(
                parsed.uri
                and any(
                    parsed.uri.startswith(p)
                    for p in ("spotify:album:", "spotify:artist:", "spotify:playlist:")
                )
            )
            if parsed.uris:
                spotify.play(
                    uris=parsed.uris,
                    device_id=parsed.device_id,
                    offset_position=parsed.offset_position,
                )
                target_desc = f"{len(parsed.uris)} track(s)"
            elif is_context and parsed.uri:
                spotify.play(
                    context_uri=parsed.uri,
                    device_id=parsed.device_id,
                    offset_position=parsed.offset_position,
                )
                target_desc = parsed.uri
            elif parsed.uri:
                spotify.play(uris=[parsed.uri], device_id=parsed.device_id)
                target_desc = parsed.uri
            else:  # pragma: no cover - guarded above
                return ToolResult(
                    ok=False,
                    tool_name="play",
                    error_code="invalid_arguments",
                    message="Missing playback target URI.",
                )
            if parsed.shuffle is not None:
                spotify.set_shuffle(parsed.shuffle, device_id=parsed.device_id)
        except SpotifyError as exc:
            return _error_result("play", exc)
        return ToolResult(
            ok=True,
            tool_name="play",
            data={
                "target": parsed.uri or parsed.uris,
                "device_id": parsed.device_id,
                "shuffle": parsed.shuffle,
            },
            message=f"Started playing {target_desc}.",
        )

    def playback_control(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("playback_control", PlaybackControlInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            action = parsed.action
            if action == "pause":
                changed = spotify.pause(device_id=parsed.device_id)
                msg = "Playback paused." if changed else "Playback is already paused."
                return ToolResult(
                    ok=True,
                    tool_name="playback_control",
                    data={"action": action, "changed": changed, "state": "paused"},
                    message=msg,
                )
            if action == "resume":
                changed = spotify.resume(device_id=parsed.device_id)
                msg = "Playback resumed." if changed else "Playback is already playing."
                return ToolResult(
                    ok=True,
                    tool_name="playback_control",
                    data={"action": action, "changed": changed, "state": "playing"},
                    message=msg,
                )
            if action == "next":
                spotify.next_track(device_id=parsed.device_id)
                return ToolResult(
                    ok=True,
                    tool_name="playback_control",
                    data={"action": action},
                    message="Skipped to the next track.",
                )
            if action == "previous":
                spotify.previous_track(
                    device_id=parsed.device_id,
                    restart_if_restricted=parsed.restart_if_restricted,
                )
                return ToolResult(
                    ok=True,
                    tool_name="playback_control",
                    data={"action": action},
                    message="Went back to the previous track.",
                )
            if action == "shuffle_on":
                spotify.set_shuffle(True, device_id=parsed.device_id)
                return ToolResult(
                    ok=True,
                    tool_name="playback_control",
                    data={"action": action, "shuffle": True},
                    message="Shuffle turned on.",
                )
            spotify.set_shuffle(False, device_id=parsed.device_id)
            return ToolResult(
                ok=True,
                tool_name="playback_control",
                data={"action": action, "shuffle": False},
                message="Shuffle turned off.",
            )
        except SpotifyError as exc:
            return _error_result("playback_control", exc)

    def set_volume(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("set_volume", SetVolumeInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            if parsed.mode == "relative":
                state = spotify.get_playback_state()
                current = (
                    state.device.volume_percent
                    if state is not None
                    and state.device is not None
                    and state.device.volume_percent is not None
                    else 50
                )
                target = current + parsed.value
            else:
                target = parsed.value
            applied = spotify.set_volume(target, device_id=parsed.device_id)
        except SpotifyError as exc:
            return _error_result("set_volume", exc)
        return ToolResult(
            ok=True,
            tool_name="set_volume",
            data={"volume_percent": applied, "mode": parsed.mode},
            message=f"Volume set to {applied}%.",
        )

    def queue_add(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("queue_add", QueueAddInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            uri = spotify.queue_add(parsed.uri, device_id=parsed.device_id)
        except SpotifyError as exc:
            return _error_result("queue_add", exc)
        return ToolResult(
            ok=True,
            tool_name="queue_add",
            data={"uri": uri},
            message="Added item to the queue.",
        )

    def queue_read(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("queue_read", EmptyInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            q = spotify.get_queue()
        except SpotifyError as exc:
            return _error_result("queue_read", exc)
        current = _format_playlist_item(q.currently_playing) if q.currently_playing else None
        upcoming = [_format_playlist_item(it) for it in q.queue[:10]]
        return ToolResult(
            ok=True,
            tool_name="queue_read",
            data={"currently_playing": current, "upcoming": upcoming, "count": len(q.queue)},
            message=f"{len(q.queue)} upcoming item(s) in queue.",
        )

    def _resolve_current_track_uri(tool_name: str, uri: str | None) -> str | ToolResult:
        if uri and uri.strip():
            return uri.strip()
        try:
            state = spotify.get_playback_state()
        except SpotifyError as exc:
            return _error_result(tool_name, exc)
        if state is None or state.track is None:
            return ToolResult(
                ok=False,
                tool_name=tool_name,
                error_code="no_active_track",
                message="Nothing is currently playing. Specify a song to like or unlike.",
            )
        return state.track.uri

    def like_track(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("like_track", TrackUriOptionalInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        target = _resolve_current_track_uri("like_track", parsed.uri)
        if isinstance(target, ToolResult):
            return target
        try:
            uri = spotify.like_track(target)
        except SpotifyError as exc:
            return _error_result("like_track", exc)
        return ToolResult(
            ok=True,
            tool_name="like_track",
            data={"uri": uri, "liked": True},
            message="Saved track to your Liked Songs.",
        )

    def unlike_track(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("unlike_track", TrackUriOptionalInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        target = _resolve_current_track_uri("unlike_track", parsed.uri)
        if isinstance(target, ToolResult):
            return target
        try:
            uri = spotify.unlike_track(target)
        except SpotifyError as exc:
            return _error_result("unlike_track", exc)
        return ToolResult(
            ok=True,
            tool_name="unlike_track",
            data={"uri": uri, "liked": False},
            message="Removed track from your Liked Songs.",
        )

    def list_playlists(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("list_playlists", ListPlaylistsInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            page = spotify.list_playlists(limit=parsed.limit, offset=parsed.offset)
        except SpotifyError as exc:
            return _error_result("list_playlists", exc)
        needle = (parsed.name_filter or "").strip().lower()
        items = [
            {
                "id": p.id,
                "uri": p.uri,
                "name": p.name,
                "owner": p.owner_name,
                "collaborative": p.collaborative,
                "total_items": p.total_items,
            }
            for p in page.items
            if not needle or needle in p.name.lower()
        ]
        return ToolResult(
            ok=True,
            tool_name="list_playlists",
            data={"playlists": items, "total": page.total, "has_next": page.has_next},
            message=f"Found {len(items)} playlist(s).",
        )

    def read_playlist(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("read_playlist", ReadPlaylistInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            page = spotify.get_playlist_items(
                parsed.playlist_id, limit=parsed.limit, offset=parsed.offset
            )
        except SpotifyError as exc:
            return _error_result("read_playlist", exc)
        formatted = [_format_playlist_item(it) for it in page.items]
        return ToolResult(
            ok=True,
            tool_name="read_playlist",
            data={"items": formatted, "total": page.total, "has_next": page.has_next},
            message=f"Read {len(formatted)} item(s) from playlist.",
        )

    def playlist_add(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("playlist_add", PlaylistEditInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            snap = spotify.add_to_playlist(
                parsed.playlist_id, parsed.track_uris, position=parsed.position
            )
        except SpotifyError as exc:
            return _error_result("playlist_add", exc)
        return ToolResult(
            ok=True,
            tool_name="playlist_add",
            data={
                "playlist_id": parsed.playlist_id,
                "added_count": len(parsed.track_uris),
                "snapshot_id": snap,
            },
            message=f"Added {len(parsed.track_uris)} track(s) to the playlist.",
        )

    def playlist_remove(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("playlist_remove", PlaylistRemoveInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            snap = spotify.remove_from_playlist(
                parsed.playlist_id, parsed.track_uris, snapshot_id=parsed.snapshot_id
            )
        except SpotifyError as exc:
            return _error_result("playlist_remove", exc)
        return ToolResult(
            ok=True,
            tool_name="playlist_remove",
            data={
                "playlist_id": parsed.playlist_id,
                "removed_count": len(parsed.track_uris),
                "snapshot_id": snap,
            },
            message=f"Removed {len(parsed.track_uris)} track(s) from the playlist.",
        )

    def list_devices(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("list_devices", EmptyInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            devices = spotify.get_devices()
        except SpotifyError as exc:
            return _error_result("list_devices", exc)
        items = [
            {
                "id": d.id,
                "name": d.name,
                "type": d.type,
                "is_active": d.is_active,
                "is_restricted": d.is_restricted,
                "volume_percent": d.volume_percent,
                "supports_volume": d.supports_volume,
            }
            for d in devices
        ]
        if not items:
            return ToolResult(
                ok=True,
                tool_name="list_devices",
                data={"devices": [], "count": 0},
                message="No Spotify Connect devices found. Open the Spotify app first.",
            )
        active_name = next((d.name for d in devices if d.is_active), None)
        summary = f"Found {len(items)} device(s)"
        if active_name:
            summary += f"; active device is {active_name}."
        else:
            summary += "; none are currently active."
        return ToolResult(
            ok=True,
            tool_name="list_devices",
            data={"devices": items, "count": len(items), "active_device": active_name},
            message=summary,
        )

    def transfer_playback(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("transfer_playback", TransferPlaybackInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            spotify.transfer_playback(parsed.device_id, play=parsed.play)
        except SpotifyError as exc:
            return _error_result("transfer_playback", exc)
        return ToolResult(
            ok=True,
            tool_name="transfer_playback",
            data={"device_id": parsed.device_id, "play": parsed.play},
            message="Transferred playback to the selected device.",
        )

    def get_now_playing(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("get_now_playing", EmptyInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            state = spotify.get_playback_state()
        except SpotifyError as exc:
            return _error_result("get_now_playing", exc)
        if state is None or state.track is None:
            return ToolResult(
                ok=True,
                tool_name="get_now_playing",
                data={"is_playing": False, "track": None},
                message="Nothing is currently playing.",
            )
        artists = [a.name for a in state.track.artists]
        return ToolResult(
            ok=True,
            tool_name="get_now_playing",
            data={
                "is_playing": state.is_playing,
                "track": state.track.name,
                "uri": state.track.uri,
                "artists": artists,
                "album": state.track.album.name if state.track.album else None,
                "progress_ms": state.progress_ms,
                "shuffle": state.shuffle_state,
                "device": state.device.name if state.device else None,
                "volume_percent": state.device.volume_percent if state.device else None,
            },
            message=(
                f"{'Playing' if state.is_playing else 'Paused'}: "
                f"{state.track.name} by {', '.join(artists)}."
            ),
        )

    specs: list[ToolSpec] = [
        ToolSpec(
            definition=_def_from_model(
                "search_music",
                (
                    "Search Spotify for tracks, artists, albums, or playlists (max 10). "
                    "Use type='artist' for 'play <artist>' and type='album' for albums."
                ),
                SearchMusicInput,
            ),
            handler=search_music,
        ),
        ToolSpec(
            definition=_def_from_model(
                "play",
                "Start playback using resolved Spotify URI(s) or album/artist/playlist URI.",
                PlayInput,
            ),
            handler=play,
            errors=(
                "invalid_arguments",
                "no_active_device",
                "premium_required",
                "restriction_violated",
                "not_found",
                "unauthorized",
                "forbidden",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "playback_control",
                "Control playback: pause, resume, next, previous, shuffle_on, or shuffle_off.",
                PlaybackControlInput,
            ),
            handler=playback_control,
            errors=(
                "invalid_arguments",
                "no_active_device",
                "premium_required",
                "restriction_violated",
                "unauthorized",
                "forbidden",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "set_volume",
                "Set Spotify playback volume (absolute 0-100 or relative delta).",
                SetVolumeInput,
            ),
            handler=set_volume,
            errors=(
                "invalid_arguments",
                "no_active_device",
                "premium_required",
                "restriction_violated",
                "forbidden",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "queue_add",
                "Add a resolved Spotify track URI to the playback queue.",
                QueueAddInput,
            ),
            handler=queue_add,
            errors=(
                "invalid_arguments",
                "no_active_device",
                "premium_required",
                "restriction_violated",
                "not_found",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "queue_read",
                "Read the currently playing item and upcoming playback queue.",
                EmptyInput,
            ),
            handler=queue_read,
        ),
        ToolSpec(
            definition=_def_from_model(
                "like_track",
                "Save a track to Liked Songs (defaults to the currently playing track).",
                TrackUriOptionalInput,
            ),
            handler=like_track,
            errors=(
                "no_active_track",
                "not_found",
                "forbidden",
                "unauthorized",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "unlike_track",
                "Remove a track from Liked Songs (defaults to the currently playing track).",
                TrackUriOptionalInput,
            ),
            handler=unlike_track,
            errors=(
                "no_active_track",
                "not_found",
                "forbidden",
                "unauthorized",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "list_playlists",
                "List the user's Spotify playlists with optional name filter.",
                ListPlaylistsInput,
            ),
            handler=list_playlists,
        ),
        ToolSpec(
            definition=_def_from_model(
                "read_playlist",
                "Read items (tracks, episodes, local, unknown) inside a Spotify playlist.",
                ReadPlaylistInput,
            ),
            handler=read_playlist,
            errors=(
                "invalid_arguments",
                "not_found",
                "forbidden",
                "unauthorized",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "playlist_add",
                "Add resolved track URIs to a user-owned or collaborative playlist.",
                PlaylistEditInput,
            ),
            handler=playlist_add,
            errors=(
                "invalid_arguments",
                "not_found",
                "forbidden",
                "unauthorized",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "playlist_remove",
                "Remove track URIs from a user-owned or collaborative playlist.",
                PlaylistRemoveInput,
            ),
            handler=playlist_remove,
            errors=(
                "invalid_arguments",
                "not_found",
                "forbidden",
                "unauthorized",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "list_devices",
                "List available Spotify Connect playback devices and which one is active.",
                EmptyInput,
            ),
            handler=list_devices,
        ),
        ToolSpec(
            definition=_def_from_model(
                "transfer_playback",
                "Transfer Spotify playback to a specific Connect device ID.",
                TransferPlaybackInput,
            ),
            handler=transfer_playback,
            errors=(
                "invalid_arguments",
                "not_found",
                "premium_required",
                "restriction_violated",
                "unauthorized",
                "forbidden",
                "rate_limited",
                "quota_exceeded",
                "server_error",
                "network_error",
            ),
        ),
        ToolSpec(
            definition=_def_from_model(
                "get_now_playing",
                "Get the currently playing track, artist, album, device, shuffle, and volume.",
                EmptyInput,
            ),
            handler=get_now_playing,
        ),
    ]
    return {spec.definition.name: spec for spec in specs}
