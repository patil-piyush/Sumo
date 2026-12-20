"""Unit tests for thin Spotify tool wrappers and error-to-message mapping."""

from __future__ import annotations

from unittest.mock import MagicMock

from src.agent.tools import build_spotify_tools
from src.spotify import (
    Album,
    Artist,
    Device,
    Episode,
    NoActiveDeviceError,
    Page,
    PlaybackState,
    PlaylistItem,
    PremiumRequiredError,
    QuotaExceededError,
    RateLimitError,
    RestrictionViolatedError,
    SearchResult,
    Track,
)


def _mock_spotify() -> MagicMock:
    return MagicMock()


def test_search_music_returns_confidence_and_handles_empty() -> None:
    sp = _mock_spotify()
    sp.search.return_value = SearchResult(
        tracks=(
            Track(
                id="t1",
                uri="spotify:track:t1",
                name="Tum Hi Ho",
                artists=(Artist(id="a1", uri="spotify:artist:a1", name="Arijit Singh"),),
                album=Album(id="al1", uri="spotify:album:al1", name="Aashiqui 2"),
            ),
        ),
        tracks_total=1,
        limit_capped=False,
    )
    tools = build_spotify_tools(sp)
    res = tools["search_music"].handler(
        {"query": "Tum Hi Ho", "type": "track", "artist_hint": "Arijit"}
    )
    assert res.ok is True
    assert res.data["candidates"][0]["confidence"] == "high"
    assert res.data["ambiguous"] is False

    sp.search.return_value = SearchResult(tracks=(), tracks_total=0)
    empty_res = tools["search_music"].handler({"query": "NoSuchSongXYZ123"})
    assert empty_res.ok is True
    assert empty_res.data["candidates"] == []
    assert "No track matches" in empty_res.message


def test_pause_resume_idempotent_bool_messages() -> None:
    sp = _mock_spotify()
    sp.pause.return_value = False
    sp.resume.return_value = True
    tools = build_spotify_tools(sp)

    r_pause = tools["playback_control"].handler({"action": "pause"})
    assert r_pause.ok is True
    assert r_pause.data["changed"] is False
    assert "already paused" in r_pause.message.lower()

    r_resume = tools["playback_control"].handler({"action": "resume"})
    assert r_resume.ok is True
    assert r_resume.data["changed"] is True
    assert "resumed" in r_resume.message.lower()


def test_error_mapping_keeps_restriction_distinct_from_permission() -> None:
    sp = _mock_spotify()
    tools = build_spotify_tools(sp)

    sp.previous_track.side_effect = RestrictionViolatedError(
        "Player command failed: Restriction violated",
        restriction_reason="skipping_prev_disallowed",
    )
    r_prev = tools["playback_control"].handler({"action": "previous"})
    assert r_prev.ok is False
    assert r_prev.error_code == "restriction_violated"
    assert r_prev.data["restriction_reason"] == "skipping_prev_disallowed"
    assert "permission" not in r_prev.message.lower()

    sp.play.side_effect = NoActiveDeviceError(available_devices=("Laptop (Computer)",))
    r_dev = tools["play"].handler({"uri": "spotify:track:t1"})
    assert r_dev.ok is False
    assert r_dev.error_code == "no_active_device"
    assert "Laptop (Computer)" in r_dev.data["available_devices"]

    sp.play.side_effect = PremiumRequiredError()
    r_prem = tools["play"].handler({"uri": "spotify:track:t1"})
    assert r_prem.error_code == "premium_required"

    sp.play.side_effect = RateLimitError(retry_after=5.0)
    r_rate = tools["play"].handler({"uri": "spotify:track:t1"})
    assert r_rate.error_code == "rate_limited"
    assert r_rate.data["retry_after_seconds"] == 5.0

    sp.play.side_effect = QuotaExceededError()
    r_quota = tools["play"].handler({"uri": "spotify:track:t1"})
    assert r_quota.error_code == "quota_exceeded"


def test_read_playlist_handles_track_episode_local_unknown() -> None:
    sp = _mock_spotify()
    sp.get_playlist_items.return_value = Page[PlaylistItem](
        items=(
            PlaylistItem(
                item_type="track",
                track=Track(id="t1", uri="spotify:track:t1", name="Normal Song"),
            ),
            PlaylistItem(
                item_type="episode",
                episode=Episode(id="e1", uri="spotify:episode:e1", name="Ep 1", show_name="Pod"),
            ),
            PlaylistItem(
                item_type="track",
                is_local=True,
                track=Track(id="", uri="spotify:local:a:b:c:1", name="Local Track", is_local=True),
            ),
            PlaylistItem(item_type="unknown"),
        ),
        total=4,
    )
    tools = build_spotify_tools(sp)
    res = tools["read_playlist"].handler({"playlist_id": "pl1"})
    assert res.ok is True
    assert [it["item_type"] for it in res.data["items"]] == [
        "track",
        "episode",
        "local",
        "unknown",
    ]


def test_relative_volume_and_like_current_track() -> None:
    sp = _mock_spotify()
    track = Track(id="t9", uri="spotify:track:t9", name="Current")
    sp.get_playback_state.return_value = PlaybackState(
        is_playing=True,
        track=track,
        device=Device(id="d1", name="Laptop", volume_percent=40),
    )
    sp.set_volume.return_value = 55
    sp.like_track.return_value = "spotify:track:t9"

    tools = build_spotify_tools(sp)
    vol_res = tools["set_volume"].handler({"mode": "relative", "value": 15})
    assert vol_res.ok is True
    sp.set_volume.assert_called_once_with(55, device_id=None)

    like_res = tools["like_track"].handler({})
    assert like_res.ok is True
    sp.like_track.assert_called_once_with("spotify:track:t9")


def test_list_devices_tool_and_album_hint_confidence() -> None:
    sp = _mock_spotify()
    sp.get_devices.return_value = [
        Device(id="d1", name="Laptop", type="Computer", is_active=True, volume_percent=50),
        Device(id="d2", name="Phone", type="Smartphone", is_active=False, volume_percent=70),
    ]
    sp.search.return_value = SearchResult(
        tracks=(
            Track(
                id="t4",
                uri="spotify:track:t4",
                name="Zingaat",
                artists=(Artist(id="a3", uri="spotify:artist:a3", name="Ajay-Atul"),),
                album=Album(id="al_s", uri="spotify:album:al_s", name="Sairat"),
            ),
        ),
        tracks_total=1,
    )
    tools = build_spotify_tools(sp)

    dev_res = tools["list_devices"].handler({})
    assert dev_res.ok is True
    assert dev_res.data["count"] == 2
    assert dev_res.data["active_device"] == "Laptop"

    s_res = tools["search_music"].handler(
        {"query": "Zingaat", "type": "track", "artist_hint": "Sairat"}
    )
    assert s_res.ok is True
    assert s_res.data["candidates"][0]["confidence"] == "high"
