"""Unit tests for typed SpotifyClient wrapper methods with mocked HTTP."""

from __future__ import annotations

import json

import httpx
import pytest

from src.spotify.auth import SpotifyAuth
from src.spotify.client import SpotifyClient
from src.spotify.errors import NoActiveDeviceError
from src.spotify.http import SpotifyHttpClient
from src.spotify.models import TokenData
from src.spotify.token_store import InMemoryTokenStore


def _make_spotify_client(handler: object) -> SpotifyClient:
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
    return SpotifyClient(SpotifyHttpClient(auth, http_client=http))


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


def test_search_clamps_limit_to_dev_mode_cap_and_skips_nulls() -> None:
    captured_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_params
        captured_params = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "tracks": {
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
                    ]
                },
                "playlists": {"items": [None]},
            },
        )

    client = _make_spotify_client(handler)
    res = client.search("One More Time", types=("track", "playlist"), limit=50)
    assert captured_params["limit"] == "10"
    assert len(res.tracks) == 1
    assert res.tracks[0].name == "One More Time"
    assert res.playlists == ()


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
    client.pause(device_id="dev1")
    client.resume(device_id="dev1")
    client.next_track()
    client.previous_track()
    assert client.set_volume(140) == 100
    assert client.set_shuffle(True) is True
    assert client.queue_add("track99") == "spotify:track:track99"

    assert seen[0][0] == "PUT" and seen[0][1] == "/v1/me/player/play"
    assert json.loads(seen[0][3]) == {"uris": ["spotify:track:abc123"]}
    assert seen[1][1] == "/v1/me/player/pause"
    assert seen[2][1] == "/v1/me/player/play"
    assert seen[3] == ("POST", "/v1/me/player/next", {}, "")
    assert seen[4] == ("POST", "/v1/me/player/previous", {}, "")
    assert seen[5][2] == {"volume_percent": "100"}
    assert seen[6][2] == {"state": "true"}
    assert seen[7][2] == {"uri": "spotify:track:track99"}


def test_library_and_playlist_endpoints_use_feb_2026_paths() -> None:
    seen: list[tuple[str, str, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, dict(request.url.params)))
        if request.url.path == "/v1/me/library/contains":
            return httpx.Response(200, json=[True])
        if request.method == "POST" and request.url.path == "/v1/me/playlists":
            return httpx.Response(
                201,
                json={"id": "pl1", "uri": "spotify:playlist:pl1", "name": "Test"},
            )
        if request.method == "GET" and request.url.path == "/v1/playlists/pl1/items":
            return httpx.Response(
                200,
                json={
                    "items": [{"item": {"id": "t1", "uri": "spotify:track:t1", "name": "Song A"}}]
                },
            )
        if request.url.path == "/v1/playlists/pl1/items":
            return httpx.Response(200, json={"snapshot_id": "snap_1"})
        return httpx.Response(200)

    client = _make_spotify_client(handler)
    client.like_track("t1")
    client.unlike_track("t1")
    assert client.is_track_liked("t1") is True
    pl = client.create_playlist("Test", public=False)
    assert pl.id == "pl1"
    assert client.add_to_playlist("pl1", ["t1"]) == "snap_1"
    items = client.get_playlist_items("pl1")
    assert [t.name for t in items] == ["Song A"]
    assert client.remove_from_playlist("pl1", ["t1"]) == "snap_1"

    assert seen[0] == ("PUT", "/v1/me/library", {"uris": "spotify:track:t1"})
    assert seen[1] == ("DELETE", "/v1/me/library", {"uris": "spotify:track:t1"})
    assert seen[2] == ("GET", "/v1/me/library/contains", {"uris": "spotify:track:t1"})
    assert seen[3][0] == "POST" and seen[3][1] == "/v1/me/playlists"
    assert seen[4][0] == "POST" and seen[4][1] == "/v1/playlists/pl1/items"
    assert seen[5][0] == "GET" and seen[5][1] == "/v1/playlists/pl1/items"
    assert seen[6][0] == "DELETE" and seen[6][1] == "/v1/playlists/pl1/items"


def test_top_items_and_recently_played() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/me/top/tracks":
            return httpx.Response(
                200,
                json={"items": [{"id": "t1", "uri": "spotify:track:t1", "name": "Top T"}]},
            )
        if request.url.path == "/v1/me/top/artists":
            return httpx.Response(
                200,
                json={"items": [{"id": "a1", "uri": "spotify:artist:a1", "name": "Top A"}]},
            )
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "track": {"id": "t2", "uri": "spotify:track:t2", "name": "Recent"},
                        "played_at": "2026-12-20T12:00:00Z",
                    }
                ]
            },
        )

    client = _make_spotify_client(handler)
    assert client.get_top_tracks(limit=5)[0].name == "Top T"
    assert client.get_top_artists(limit=5)[0].name == "Top A"
    recent = client.get_recently_played(limit=5)
    assert recent[0].track.name == "Recent"
    assert recent[0].played_at == "2026-12-20T12:00:00Z"
