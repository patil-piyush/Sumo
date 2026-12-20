"""Unit tests for TasteProfileBuilder (sparse data, playlists, mixed item types)."""

from __future__ import annotations

from unittest.mock import MagicMock

from src.memory import MemoryService, TasteProfileBuilder, open_database
from src.spotify import Artist, Episode, Page, Playlist, PlaylistItem, Track


def test_sparse_taste_profile_reports_low_confidence_and_handles_item_types() -> None:
    conn = open_database(":memory:")
    memory = MemoryService(conn)
    sp = MagicMock()

    ajay = Artist(id="a1", uri="spotify:artist:a1", name="Ajay-Atul", genres=("marathi",))
    sp.get_top_artists.return_value = Page[Artist](items=(ajay,), total=1)
    sp.get_top_tracks.return_value = Page[Track](items=(), total=0)
    sp.get_recently_played.return_value = Page(items=(), total=0)
    sp.list_playlists.return_value = Page[Playlist](
        items=(Playlist(id="pl1", uri="spotify:playlist:pl1", name="Evening Drive"),),
        total=1,
    )
    sp.get_playlist_items.return_value = Page[PlaylistItem](
        items=(
            PlaylistItem(
                item_type="track",
                track=Track(id="t1", uri="spotify:track:t1", name="Zingaat", artists=(ajay,)),
            ),
            PlaylistItem(
                item_type="episode",
                episode=Episode(id="e1", uri="spotify:episode:e1", name="Podcast Ep"),
            ),
            PlaylistItem(
                item_type="track",
                is_local=True,
                track=Track(id="", uri="spotify:local:a:b:c:1", name="Local", is_local=True),
            ),
            PlaylistItem(item_type="unknown"),
        ),
        total=4,
    )

    builder = TasteProfileBuilder(sp, memory)
    liked = [Track(id="t2", uri="spotify:track:t2", name="Tum Hi Ho", artists=(ajay,))]
    snap = builder.rebuild(liked_tracks=liked)

    assert snap.summary.confidence == "low"
    assert "sparse" in snap.summary.confidence_note.lower()
    assert snap.summary.skipped_non_track_items == 3
    assert snap.summary.playlist_item_count == 1
    assert snap.summary.liked_track_count == 1
    assert "spotify:track:t1" in snap.summary.familiar_track_uris
    assert "spotify:track:t2" in snap.summary.familiar_track_uris
    assert "playlists" in snap.summary.sources_used
    assert "liked_songs" in snap.summary.sources_used

    # Cached snapshot reused when fresh (not rebuilt on every command).
    sp.get_top_artists.reset_mock()
    reused = builder.get_or_rebuild(max_age_hours=24.0)
    assert reused.id == snap.id
    sp.get_top_artists.assert_not_called()
    conn.close()
