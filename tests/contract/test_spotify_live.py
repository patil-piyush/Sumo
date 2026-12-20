"""Opt-in live contract tests against the owner's real Spotify account.

Run explicitly with:
    pytest -m live
"""

from __future__ import annotations

import pytest

from src.config import load_config
from src.spotify import SpotifyAuth, SpotifyClient, SpotifyHttpClient


@pytest.fixture()
def live_client() -> SpotifyClient:
    cfg = load_config(".env")
    auth = SpotifyAuth(
        client_id=cfg.spotify_client_id,
        redirect_uri=cfg.spotify_redirect_uri,
    )
    if auth.load_token() is None:
        pytest.skip("Not logged in to Spotify. Run `python scripts/spotify_cli.py login` first.")
    return SpotifyClient(SpotifyHttpClient(auth))


@pytest.mark.live
def test_live_search(live_client: SpotifyClient) -> None:
    res = live_client.search("Daft Punk", types=("track",), limit=5)
    assert len(res.tracks) > 0


@pytest.mark.live
def test_live_devices_and_playlists(live_client: SpotifyClient) -> None:
    devices = live_client.get_devices()
    assert isinstance(devices, list)
    playlists = live_client.list_playlists(limit=5)
    assert isinstance(playlists.items, tuple)


@pytest.mark.live
def test_live_taste_endpoints(live_client: SpotifyClient) -> None:
    tracks = live_client.get_top_tracks(limit=5)
    artists = live_client.get_top_artists(limit=5)
    recent = live_client.get_recently_played(limit=5)
    assert isinstance(tracks.items, tuple)
    assert isinstance(artists.items, tuple)
    assert isinstance(recent.items, tuple)
