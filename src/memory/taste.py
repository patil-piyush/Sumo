"""Taste profile builder combining top items, recently played, playlists, and liked songs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from src.memory.models import ConfidenceLevel, TasteSnapshot, TasteSummary
from src.memory.service import MemoryService
from src.spotify import SpotifyClient, SpotifyError, Track


class TasteProfileBuilder:
    """Builds structured, sparse-data-aware taste profiles on demand or on a schedule."""

    def __init__(
        self,
        spotify: SpotifyClient,
        memory: MemoryService,
        *,
        max_playlists_to_scan: int = 10,
        max_items_per_playlist: int = 50,
    ) -> None:
        self._spotify = spotify
        self._memory = memory
        self._max_playlists = max_playlists_to_scan
        self._max_items = max_items_per_playlist

    def get_or_rebuild(
        self,
        *,
        max_age_hours: float = 24.0,
        force: bool = False,
        liked_tracks: Sequence[Track] = (),
    ) -> TasteSnapshot:
        """Return latest snapshot unless forced or stale (never rebuilds on every turn)."""
        latest = self._memory.get_latest_taste_snapshot()
        if latest is not None and not force:
            try:
                created = datetime.fromisoformat(latest.created_at)
                if created.tzinfo is None:
                    created = created.replace(tzinfo=UTC)
                if datetime.now(UTC) - created < timedelta(hours=max_age_hours):
                    return latest
            except ValueError:
                pass
        return self.rebuild(liked_tracks=liked_tracks)

    def rebuild(self, *, liked_tracks: Sequence[Track] = ()) -> TasteSnapshot:
        """Fetch Spotify taste signals, summarize them, and store a new TasteSnapshot."""
        artist_counts: Counter[str] = Counter()
        genre_counts: Counter[str] = Counter()
        track_labels: list[str] = []
        familiar_uris: set[str] = set()
        playlist_names: list[str] = []
        sources_used: list[str] = []
        recent_count = 0
        playlist_item_count = 0
        skipped_non_tracks = 0

        # 1. Top artists & tracks (may be sparse on new/Development Mode accounts).
        try:
            top_artists_page = self._spotify.get_top_artists(time_range="medium_term", limit=20)
            if top_artists_page.items:
                sources_used.append("top_artists")
            for artist in top_artists_page.items:
                artist_counts[artist.name] += 3
                for genre in artist.genres:
                    genre_counts[genre] += 2
        except SpotifyError:
            pass

        try:
            top_tracks_page = self._spotify.get_top_tracks(time_range="medium_term", limit=20)
            if top_tracks_page.items:
                sources_used.append("top_tracks")
            for track in top_tracks_page.items:
                familiar_uris.add(track.uri)
                primary = track.artists[0].name if track.artists else ""
                track_labels.append(f"{track.name} - {primary}" if primary else track.name)
                for artist in track.artists:
                    artist_counts[artist.name] += 2
        except SpotifyError:
            pass

        # 2. Recently played (may be empty as observed live in Phase 1).
        try:
            recent_page = self._spotify.get_recently_played(limit=20)
            recent_count = len(recent_page.items)
            if recent_count > 0:
                sources_used.append("recently_played")
            for entry in recent_page.items:
                familiar_uris.add(entry.track.uri)
                for artist in entry.track.artists:
                    artist_counts[artist.name] += 1
        except SpotifyError:
            pass

        # 3. Supplied liked tracks (note: locked Phase 1 SpotifyClient has no list-saved endpoint).
        liked_count = len(liked_tracks)
        if liked_count > 0:
            sources_used.append("liked_songs")
            for track in liked_tracks:
                familiar_uris.add(track.uri)
                primary = track.artists[0].name if track.artists else ""
                label = f"{track.name} - {primary}" if primary else track.name
                if label not in track_labels:
                    track_labels.append(label)
                for artist in track.artists:
                    artist_counts[artist.name] += 2

        # 4. User playlists (handles track, episode, local, unknown safely).
        try:
            playlists_page = self._spotify.list_playlists(limit=self._max_playlists)
            if playlists_page.items:
                sources_used.append("playlists")
            for pl in playlists_page.items:
                playlist_names.append(pl.name)
                try:
                    items_page = self._spotify.get_playlist_items(pl.id, limit=self._max_items)
                except SpotifyError:
                    continue
                for item in items_page.items:
                    if item.item_type != "track" or item.is_local or item.track is None:
                        skipped_non_tracks += 1
                        continue
                    playlist_item_count += 1
                    familiar_uris.add(item.track.uri)
                    primary = item.track.artists[0].name if item.track.artists else ""
                    label = f"{item.track.name} - {primary}" if primary else item.track.name
                    if label not in track_labels and len(track_labels) < 30:
                        track_labels.append(label)
                    for artist in item.track.artists:
                        artist_counts[artist.name] += 1
        except SpotifyError:
            pass

        total_signals = len(familiar_uris)
        confidence: ConfidenceLevel
        if total_signals >= 40 and len(sources_used) >= 2:
            confidence = "high"
            note = "Built from rich listening history and playlists."
        elif total_signals >= 10:
            confidence = "medium"
            note = "Moderate taste signal; supplemented with user playlists."
        else:
            confidence = "low"
            note = (
                "Sparse Spotify listening data (few top items or empty recently-played). "
                "Add preferences or playlists to improve personalization."
            )

        top_artists = tuple(name for name, _ in artist_counts.most_common(12))
        top_genres = tuple(g for g, _ in genre_counts.most_common(8))
        top_tracks = tuple(track_labels[:12])

        summary_parts = [f"Taste confidence: {confidence} ({note})"]
        if top_artists:
            summary_parts.append("Frequent artists: " + ", ".join(top_artists[:8]))
        if top_genres:
            summary_parts.append("Genres: " + ", ".join(top_genres[:6]))
        if playlist_names:
            summary_parts.append("Playlists: " + ", ".join(playlist_names[:6]))
        if not sources_used:
            summary_parts.append("No Spotify taste signals were available yet.")

        summary = TasteSummary(
            top_artists=top_artists,
            top_tracks=top_tracks,
            familiar_track_uris=tuple(sorted(familiar_uris)),
            genres=top_genres,
            playlist_names=tuple(playlist_names[:20]),
            recent_track_count=recent_count,
            liked_track_count=liked_count,
            playlist_count=len(playlist_names),
            playlist_item_count=playlist_item_count,
            skipped_non_track_items=skipped_non_tracks,
            sources_used=tuple(sources_used),
            confidence=confidence,
            confidence_note=note,
            summary_text=" | ".join(summary_parts),
        )
        return self._memory.save_taste_snapshot(summary, source_range="combined")
