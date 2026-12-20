"""Unit tests for typed SpotifyClient wrapper methods with mocked HTTP."""

from __future__ import annotations

import json

import httpx
import pytest

from src.spotify.auth import SpotifyAuth
from src.spotify.client import SpotifyClient
from src.spotify.errors import NoActiveDeviceError, RestrictionViolatedError
from src.spotify.http import SpotifyHttpClient
from src.spotify.models import TokenData
from src.spotify.token_store import InMemoryTokenStore


def _make_spotify_client(handler: object, *, enforce_search_cap: bool = True) -> SpotifyClient:
    store = InMemoryTokenStore(
        initial=TokenData(access_token="tok", refresh_token="ref", expires_at=9999.0)
    )
    http = httpx.Client(transport=httpx.MockTransport(handler))  # type: ignore[arg-type]
    auth = SpotifyAuth(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        token_store=store,
        http_client=http,
        clock=lambda: 1000.0,
    )
    return SpotifyClient(
        SpotifyHttpClient(auth, http_client=http),
        enforce_search_cap=enforce_search_cap,
    )


def test_select_device_prefers_active_then_preferred_then_raises() -> None:
    idle_devices = {
        "devices": [
            {"id": "dev1", "name": "Laptop", "type": "Computer", "is_active": False},
            {"id": "dev2", "name": "Phone", "type": "Smartphone", "is_active": False},
        ]
    }
    active_devices = {
        "devices": [
            {"id": "dev1", "name": "Laptop", "type": "Computer", "is_active": False},
            {"id": "dev2", "name": "Phone", "type": "Smartphone", "is_active": True},
        ]
    }

    client_active = _make_spotify_client(lambda _r: httpx.Response(200, json=active_devices))
    assert client_active.select_device(preferred_device_id="dev1").id == "dev2"

    client_idle = _make_spotify_client(lambda _r: httpx.Response(200, json=idle_devices))
    assert client_idle.select_device(preferred_device_id="dev1").id == "dev1"

    with pytest.raises(NoActiveDeviceError, match="Laptop"):
        client_idle.select_device()

    client_empty = _make_spotify_client(lambda _r: httpx.Response(200, json={"devices": []}))
    with pytest.raises(NoActiveDeviceError, match="No active Spotify device"):
        client_empty.select_device()


def test_transfer_playback_sends_device_ids_payload() -> None:
    seen: list[tuple[str, str, dict[str, object]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, json.loads(request.content.decode("utf-8"))))
        return httpx.Response(204)

    client = _make_spotify_client(handler)
    client.transfer_playback("dev_laptop", play=True)
    assert seen == [("PUT", "/v1/me/player", {"device_ids": ["dev_laptop"], "play": True})]


def test_search_respects_cap_flag_and_returns_totals() -> None:
    captured_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_params.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "tracks": {
                    "total": 42,
                    "items": [
                        {
                            "id": "t1",
                            "uri": "spotify:track:t1",
                            "name": "One More Time",
                            "artists": [{"id": "a1", "uri": "spotify:artist:a1", "name": "DP"}],
                            "album": {"id": "al1", "uri": "spotify:album:al1", "name": "Discovery"},
                            "duration_ms": 320000,
                        },
                        None,
                    ],
                },
                "playlists": {"total": 0, "items": [None]},
            },
        )

    client_capped = _make_spotify_client(handler, enforce_search_cap=True)
    res = client_capped.search("One More Time", types=("track", "playlist"), limit=50)
    assert captured_params[0]["limit"] == "10"
    assert res.limit_capped is True
    assert res.tracks_total == 42
    assert res.playlists_total == 0
    assert len(res.tracks) == 1
    assert res.tracks[0].name == "One More Time"

    client_uncapped = _make_spotify_client(handler, enforce_search_cap=False)
    res2 = client_uncapped.search("One More Time", types=("track",), limit=25)
    assert captured_params[1]["limit"] == "25"
    assert res2.limit_capped is False


def test_idempotent_pause_and_resume() -> None:
    calls: list[tuple[str, str]] = []
    playing = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal playing
        calls.append((request.method, request.url.path))
        if request.method == "GET" and request.url.path == "/v1/me/player":
            return httpx.Response(
                200,
                json={"is_playing": playing, "device": {"id": "dev1", "name": "Laptop"}},
            )
        if request.method == "PUT" and request.url.path == "/v1/me/player/pause":
            playing = False
            return httpx.Response(204)
        if request.method == "PUT" and request.url.path == "/v1/me/player/play":
            playing = True
            return httpx.Response(204)
        return httpx.Response(204)

    client = _make_spotify_client(handler)
    # Already paused -> no PUT /pause sent
    assert client.pause(device_id="dev1") is False
    assert ("PUT", "/v1/me/player/pause") not in calls

    # Resume when paused -> sends PUT /play
    assert client.resume(device_id="dev1") is True
    assert playing is True

    # Already playing -> no second PUT /play sent
    calls.clear()
    assert client.resume(device_id="dev1") is False
    assert calls == [("GET", "/v1/me/player")]

    # Pause when playing -> sends PUT /pause
    assert client.pause(device_id="dev1") is True
    assert playing is False


def test_pause_race_restriction_rechecks_state() -> None:
    state_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal state_calls
        if request.method == "GET" and request.url.path == "/v1/me/player":
            state_calls += 1
            return httpx.Response(200, json={"is_playing": state_calls == 1})
        return httpx.Response(
            403,
            json={
                "error": {
                    "status": 403,
                    "message": "Player command failed: Restriction violated",
                    "reason": "pausing_disallowed",
                }
            },
        )

    client = _make_spotify_client(handler)
    assert client.pause() is False


def test_previous_track_restriction_default_and_restart_flag() -> None:
    seen: list[tuple[str, str, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, dict(request.url.params)))
        if request.url.path == "/v1/me/player/previous":
            return httpx.Response(
                403,
                json={
                    "error": {
                        "status": 403,
                        "message": "Player command failed: Restriction violated",
                        "reason": "skipping_prev_disallowed",
                    }
                },
            )
        return httpx.Response(204)

    client = _make_spotify_client(handler)
    with pytest.raises(RestrictionViolatedError) as exc_info:
        client.previous_track()
    assert exc_info.value.restriction_reason == "skipping_prev_disallowed"

    seen.clear()
    client.previous_track(device_id="dev1", restart_if_restricted=True)
    assert seen[1] == ("PUT", "/v1/me/player/seek", {"position_ms": "0", "device_id": "dev1"})


def test_playback_controls_send_expected_requests() -> None:
    seen: list[tuple[str, str, dict[str, str], str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            (
                request.method,
                request.url.path,
                dict(request.url.params),
                request.content.decode("utf-8"),
            )
        )
        return httpx.Response(204)

    client = _make_spotify_client(handler)
    client.play(uris=["abc123"], device_id="dev1")
    client.next_track()
    assert client.set_volume(140) == 100
    assert client.set_shuffle(True) is True
    assert client.queue_add("track99") == "spotify:track:track99"

    assert seen[0][0] == "PUT" and seen[0][1] == "/v1/me/player/play"
    assert json.loads(seen[0][3]) == {"uris": ["spotify:track:abc123"]}
    assert seen[1] == ("POST", "/v1/me/player/next", {}, "")
    assert seen[2][2] == {"volume_percent": "100"}
    assert seen[3][2] == {"state": "true"}
    assert seen[4][2] == {"uri": "spotify:track:track99"}


def test_get_queue_parses_tracks_and_episodes() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "currently_playing": {
                    "type": "track",
                    "id": "t1",
                    "uri": "spotify:track:t1",
                    "name": "Now",
                },
                "queue": [
                    {"type": "track", "id": "t2", "uri": "spotify:track:t2", "name": "Next Song"},
                    {
                        "type": "episode",
                        "id": "e1",
                        "uri": "spotify:episode:e1",
                        "name": "Pod Ep",
                        "show": {"name": "Cool Show"},
                    },
                ],
            },
        )

    client = _make_spotify_client(handler)
    q = client.get_queue()
    assert q.currently_playing is not None and q.currently_playing.item_type == "track"
    assert [it.item_type for it in q.queue] == ["track", "episode"]
    assert q.queue[1].episode is not None and q.queue[1].episode.show_name == "Cool Show"


def test_library_batch_chunking_at_40() -> None:
    calls: list[tuple[str, str, int]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        uris = request.url.params["uris"].split(",")
        calls.append((request.method, request.url.path, len(uris)))
        if request.method == "GET":
            return httpx.Response(200, json=[i % 2 == 0 for i in range(len(uris))])
        return httpx.Response(200)

    client = _make_spotify_client(handler)
    ids = [f"t{i}" for i in range(45)]
    saved = client.like_items(ids)
    assert len(saved) == 45
    liked_map = client.are_items_liked(ids)
    assert len(liked_map) == 45
    assert liked_map["spotify:track:t0"] is True
    client.unlike_items(ids)

    assert calls == [
        ("PUT", "/v1/me/library", 40),
        ("PUT", "/v1/me/library", 5),
        ("GET", "/v1/me/library/contains", 40),
        ("GET", "/v1/me/library/contains", 5),
        ("DELETE", "/v1/me/library", 40),
        ("DELETE", "/v1/me/library", 5),
    ]


def test_playlist_items_types_totals_and_batch_chunking_at_100() -> None:
    add_bodies: list[dict[str, object]] = []
    remove_bodies: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET" and request.url.path == "/v1/me/playlists":
            return httpx.Response(
                200,
                json={
                    "total": 12,
                    "limit": 10,
                    "offset": 0,
                    "next": "https://api.spotify.com/v1/me/playlists?offset=10",
                    "items": [{"id": "pl1", "uri": "spotify:playlist:pl1", "name": "Test"}],
                },
            )
        if request.method == "GET" and request.url.path == "/v1/playlists/pl1/items":
            return httpx.Response(
                200,
                json={
                    "total": 3,
                    "limit": 50,
                    "offset": 0,
                    "next": None,
                    "items": [
                        {
                            "added_at": "2026-12-20T00:00:00Z",
                            "item": {
                                "type": "track",
                                "id": "t1",
                                "uri": "spotify:track:t1",
                                "name": "Song A",
                            },
                        },
                        {
                            "item": {
                                "type": "episode",
                                "id": "e1",
                                "uri": "spotify:episode:e1",
                                "name": "Ep 1",
                            }
                        },
                        {"item": {"type": "other", "id": "x1"}},
                    ],
                },
            )
        if request.method == "POST" and request.url.path == "/v1/playlists/pl1/items":
            add_bodies.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"snapshot_id": f"add_{len(add_bodies)}"})
        if request.method == "DELETE" and request.url.path == "/v1/playlists/pl1/items":
            remove_bodies.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"snapshot_id": f"rem_{len(remove_bodies)}"})
        return httpx.Response(200)

    client = _make_spotify_client(handler)
    pl_page = client.list_playlists(limit=10)
    assert pl_page.total == 12
    assert pl_page.has_next is True

    items_page = client.get_playlist_items("pl1")
    assert items_page.total == 3
    assert items_page.has_next is False
    assert [i.item_type for i in items_page.items] == ["track", "episode", "unknown"]
    assert items_page.items[0].added_at == "2026-12-20T00:00:00Z"

    uris = [f"t{i}" for i in range(120)]
    assert client.add_to_playlist("pl1", uris, position=5) == "add_2"
    assert len(add_bodies) == 2
    assert add_bodies[0]["position"] == 5
    assert add_bodies[1]["position"] == 105

    assert client.remove_from_playlist("pl1", uris, snapshot_id="s0") == "rem_2"
    assert len(remove_bodies) == 2
    assert remove_bodies[0]["snapshot_id"] == "s0"
    assert remove_bodies[1]["snapshot_id"] == "rem_1"


def test_top_items_and_recently_played_return_pages() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/me/top/tracks":
            return httpx.Response(
                200,
                json={
                    "total": 50,
                    "limit": 5,
                    "offset": 0,
                    "next": "https://api.spotify.com/v1/me/top/tracks?offset=5",
                    "items": [{"id": "t1", "uri": "spotify:track:t1", "name": "Top T"}],
                },
            )
        if request.url.path == "/v1/me/top/artists":
            return httpx.Response(
                200,
                json={
                    "total": 10,
                    "limit": 5,
                    "offset": 0,
                    "next": None,
                    "items": [{"id": "a1", "uri": "spotify:artist:a1", "name": "Top A"}],
                },
            )
        return httpx.Response(
            200,
            json={
                "next": "https://api.spotify.com/v1/me/player/recently-played?before=1",
                "items": [
                    {
                        "track": {"id": "t2", "uri": "spotify:track:t2", "name": "Recent"},
                        "played_at": "2026-12-20T12:00:00Z",
                    }
                ],
            },
        )

    client = _make_spotify_client(handler)
    top_t = client.get_top_tracks(limit=5)
    assert top_t.total == 50 and top_t.has_next is True and top_t.items[0].name == "Top T"
    top_a = client.get_top_artists(limit=5)
    assert top_a.total == 10 and top_a.has_next is False and top_a.items[0].name == "Top A"
    recent = client.get_recently_played(limit=5)
    assert recent.total is None and recent.has_next is True
    assert recent.items[0].track.name == "Recent"
