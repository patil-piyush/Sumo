"""Unit tests for Phase 3 PlaylistPipeline and the 18-case playlist eval suite."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

from scripts.run_playlist_eval import DEFAULT_PLAYLIST_CASES, run_playlist_eval
from src.agent import PlaylistPipeline
from src.memory import MemoryService, TasteSummary, open_database
from src.providers import ChatResponse, FakeProvider
from src.spotify import Artist, Playlist, SearchResult, Track


def _make_setup() -> tuple[MagicMock, MemoryService]:
    conn = open_database(":memory:", load_vec=False)
    memory = MemoryService(conn)
    memory.add_preference("dislike", "Blocked Artist")
    memory.save_taste_snapshot(
        TasteSummary(
            familiar_track_uris=("spotify:track:fam1", "spotify:track:fam2"),
            sources_used=("playlists",),
            confidence="low",
            summary_text="Frequent artists: Arijit Singh",
        )
    )
    sp = MagicMock()
    sp.create_playlist.return_value = Playlist(
        id="pl_new",
        uri="spotify:playlist:pl_new",
        name="My Mix",
        external_url="https://open.spotify.com/playlist/pl_new",
    )
    sp.add_to_playlist.return_value = "snap_1"
    return sp, memory


def test_pipeline_asks_size_and_respects_approval_policy() -> None:
    sp, memory = _make_setup()
    provider = FakeProvider()
    pipeline = PlaylistPipeline(spotify=sp, provider=provider, memory=memory)

    no_size = pipeline.generate("chill vibes", size=None, explicit_request=True)
    assert no_size.status == "needs_size"
    assert "how many" in no_size.message.lower()
    sp.create_playlist.assert_not_called()

    suggested = pipeline.generate("evening jazz", size=8, explicit_request=False)
    assert suggested.status == "needs_approval"
    sp.create_playlist.assert_not_called()

    # Auto-create toggle allows agent-suggested playlists to proceed.
    memory.update_settings(auto_create_playlists=True)
    provider.queue(ChatResponse(content=json.dumps([{"title": "Fam One", "artist": "Arijit"}])))
    sp.search.return_value = SearchResult(
        tracks=(
            Track(
                id="fam1",
                uri="spotify:track:fam1",
                name="Fam One",
                artists=(Artist(id="a1", uri="spotify:artist:a1", name="Arijit"),),
            ),
        ),
        tracks_total=1,
    )
    auto_res = pipeline.generate("evening jazz", size=1, explicit_request=False)
    assert auto_res.status == "created"
    assert auto_res.tracks_added == 1


def test_pipeline_dedupes_filters_dislikes_and_honors_new_songs_toggle() -> None:
    sp, memory = _make_setup()
    catalog = {
        "fam one": Track(
            id="fam1",
            uri="spotify:track:fam1",
            name="Fam One",
            artists=(Artist(id="a1", uri="spotify:artist:a1", name="Good Artist"),),
        ),
        "bad song": Track(
            id="bad1",
            uri="spotify:track:bad1",
            name="Bad Song",
            artists=(Artist(id="ab", uri="spotify:artist:ab", name="Blocked Artist"),),
        ),
        "new discovery": Track(
            id="new1",
            uri="spotify:track:new1",
            name="New Discovery",
            artists=(Artist(id="an", uri="spotify:artist:an", name="Fresh Artist"),),
        ),
    }

    def _search(q: str, **_kw: object) -> SearchResult:
        ql = q.lower()
        for key, track in catalog.items():
            if key in ql:
                return SearchResult(tracks=(track,), tracks_total=1)
        return SearchResult(tracks=(), tracks_total=0)

    sp.search.side_effect = _search
    candidates = json.dumps(
        [
            {"title": "Fam One", "artist": "Good Artist"},
            {"title": "Fam One", "artist": "Good Artist"},  # duplicate
            {"title": "Bad Song", "artist": "Blocked Artist"},  # dislike
            {"title": "No Such Song", "artist": "Nobody"},  # unresolved
            {"title": "New Discovery", "artist": "Fresh Artist"},  # discovery
        ]
    )

    # new_songs_enabled=False -> excludes "New Discovery"
    pipeline_fam = PlaylistPipeline(
        spotify=sp,
        provider=FakeProvider(responses=[ChatResponse(content=candidates)]),
        memory=memory,
    )
    res_fam = pipeline_fam.generate("mix", size=3, new_songs_enabled=False)
    assert res_fam.status == "created"
    assert res_fam.tracks_added == 1
    assert res_fam.duplicates_removed == 1
    assert res_fam.dislikes_filtered == 1
    assert res_fam.unresolved_count == 1
    assert [t.uri for t in res_fam.resolved_tracks] == ["spotify:track:fam1"]

    # new_songs_enabled=True -> includes "New Discovery"
    pipeline_new = PlaylistPipeline(
        spotify=sp,
        provider=FakeProvider(responses=[ChatResponse(content=candidates)]),
        memory=memory,
    )
    res_new = pipeline_new.generate("mix", size=3, new_songs_enabled=True)
    assert res_new.tracks_added == 2
    assert {t.uri for t in res_new.resolved_tracks} == {
        "spotify:track:fam1",
        "spotify:track:new1",
    }
    assert len(memory.list_created_playlists()) == 2


def test_playlist_eval_suite_has_15_to_20_cases_and_passes_mock_ci() -> None:
    payload = json.loads(Path(DEFAULT_PLAYLIST_CASES).read_text(encoding="utf-8"))
    cases = payload["cases"]
    assert 15 <= len(cases) <= 20

    report = run_playlist_eval(cases, mode="mock", provider_kind="fake", model="fake-tool-model")
    assert report["failed"] == 0
    assert report["avg_valid_track_rate"] >= 80.0
    assert report["size_accuracy"] == 100.0
