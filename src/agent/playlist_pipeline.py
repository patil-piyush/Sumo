"""Playlist generation pipeline (ADR-010, ADR-012, docs/05, docs/07).

Handles the 10-per-query Development Mode search cap by issuing targeted
multi-query resolution per candidate, deduplicating, filtering dislikes,
honoring the new-songs toggle, and enforcing size & approval policies.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict

from src.memory import MemoryService, TasteProfileBuilder
from src.providers import GenerationConfig, LLMProvider, Message
from src.spotify import SpotifyClient, SpotifyError, Track

PipelineStatus = Literal["created", "preview", "needs_size", "needs_approval", "empty", "error"]

_JSON_ARRAY_RE = re.compile(r"\[.*\]", re.DOTALL)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


class CandidateTrack(BaseModel):
    """Single song candidate proposed by the LLM before Spotify resolution."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    title: str
    artist: str = ""


class ResolvedTrackSummary(BaseModel):
    """Compact summary of a track resolved against Spotify's real catalog."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    uri: str
    name: str
    artists: tuple[str, ...] = ()
    is_familiar: bool = False


class PlaylistPipelineResult(BaseModel):
    """Structured truthful outcome of a playlist generation request."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    status: PipelineStatus
    name: str = ""
    playlist_id: str | None = None
    playlist_url: str | None = None
    size_requested: int | None = None
    tracks_added: int = 0
    candidates_proposed: int = 0
    unresolved_count: int = 0
    duplicates_removed: int = 0
    dislikes_filtered: int = 0
    new_songs_enabled: bool = True
    sample_tracks: tuple[str, ...] = ()
    resolved_tracks: tuple[ResolvedTrackSummary, ...] = ()
    dropped_candidates: tuple[str, ...] = ()
    latency_ms: float = 0.0
    error_code: str | None = None
    message: str


def _norm_key(title: str, artist: str) -> str:
    t = _NON_ALNUM_RE.sub(" ", title.lower()).strip()
    a = _NON_ALNUM_RE.sub(" ", artist.lower()).strip()
    return f"{t}|{a}"


def _parse_candidates(raw_text: str) -> list[CandidateTrack]:
    """Parse LLM JSON array of {title, artist} objects safely (never invents URIs)."""
    text = raw_text.strip()
    match = _JSON_ARRAY_RE.search(text)
    if not match:
        return []
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    out: list[CandidateTrack] = []
    for entry in parsed:
        if isinstance(entry, dict) and entry.get("title"):
            out.append(
                CandidateTrack(
                    title=str(entry["title"]).strip(),
                    artist=str(entry.get("artist", "")).strip(),
                )
            )
        elif isinstance(entry, str) and entry.strip():
            parts = entry.split(" - ", 1)
            out.append(
                CandidateTrack(
                    title=parts[0].strip(),
                    artist=parts[1].strip() if len(parts) > 1 else "",
                )
            )
    return out


def _matches_dislike(track: Track, dislikes: Sequence[str]) -> bool:
    if not dislikes:
        return False
    title_l = track.name.lower()
    artists_l = " ".join(a.name.lower() for a in track.artists)
    for raw in dislikes:
        needle = raw.strip().lower()
        if not needle:
            continue
        if needle in title_l or needle in artists_l:
            return True
    return False


class PlaylistPipeline:
    """End-to-end grounded playlist creator over LLMProvider + locked SpotifyClient."""

    def __init__(
        self,
        *,
        spotify: SpotifyClient,
        provider: LLMProvider,
        memory: MemoryService,
        taste_builder: TasteProfileBuilder | None = None,
        generation_config: GenerationConfig | None = None,
        search_limit_per_query: int = 5,
    ) -> None:
        self._spotify = spotify
        self._provider = provider
        self._memory = memory
        self._taste_builder = taste_builder
        self._generation_config = generation_config
        self._search_limit = max(1, min(search_limit_per_query, 10))

    def _resolve_candidate(self, candidate: CandidateTrack) -> Track | None:
        """Resolve one candidate via targeted title+artist search then title-only fallback."""
        queries: list[str] = []
        if candidate.artist:
            queries.append(f"{candidate.title} {candidate.artist}")
        queries.append(candidate.title)

        title_l = candidate.title.lower()
        artist_l = candidate.artist.lower()
        for q in queries:
            res = self._spotify.search(q, types=("track",), limit=self._search_limit)
            if not res.tracks:
                continue
            # Prefer exact title + artist match when present.
            for track in res.tracks:
                t_match = title_l in track.name.lower() or track.name.lower() in title_l
                a_match = (not artist_l) or any(
                    artist_l in a.name.lower() or a.name.lower() in artist_l for a in track.artists
                )
                if t_match and a_match:
                    return track
            # Otherwise fall back to top result only if title reasonably matches.
            top = res.tracks[0]
            if title_l in top.name.lower() or top.name.lower() in title_l:
                return top
        return None

    def _propose_candidates(
        self,
        *,
        prompt: str,
        target_count: int,
        new_songs_enabled: bool,
        taste_text: str,
        dislikes: Sequence[str],
    ) -> list[CandidateTrack]:
        # Over-request ~1.5x so unresolved/deduped/filtered tracks still hit target size.
        ask_count = max(target_count + 3, int(target_count * 1.5))
        discovery_rule = (
            "Mix familiar tracks matching the user's taste with fresh discoveries."
            if new_songs_enabled
            else "Suggest only familiar tracks matching the user's existing taste and playlists."
        )
        dislike_rule = f"Avoid these dislikes: {', '.join(dislikes)}." if dislikes else ""
        sys_msg = (
            "You are a music curator. Return ONLY a JSON array of objects "
            '[{"title": "Song Name", "artist": "Artist Name"}]. '
            "No commentary, no markdown, no Spotify URIs."
        )
        user_msg = (
            f"Playlist request: {prompt}\n"
            f"Propose exactly {ask_count} real songs.\n"
            f"{discovery_rule}\n"
            f"{dislike_rule}\n" + (f"User taste context: {taste_text}\n" if taste_text else "")
        )
        response = self._provider.chat(
            [Message(role="system", content=sys_msg), Message(role="user", content=user_msg)],
            config=self._generation_config,
        )
        return _parse_candidates(response.content)

    def generate(
        self,
        prompt: str,
        *,
        size: int | None = None,
        explicit_request: bool = True,
        name: str | None = None,
        new_songs_enabled: bool | None = None,
        auto_create: bool | None = None,
        public: bool = False,
        dry_run: bool = False,
    ) -> PlaylistPipelineResult:
        """Run the full grounded playlist pipeline and return a truthful result."""
        started = time.perf_counter()
        settings = self._memory.get_settings()

        # 1. Size rule (owner decision: ask when missing if policy is 'ask').
        effective_size = size
        if effective_size is None:
            if settings.default_playlist_size_policy == "default_15":
                effective_size = 15
            elif settings.default_playlist_size_policy == "default_20":
                effective_size = 20
            else:
                return PlaylistPipelineResult(
                    status="needs_size",
                    message=(f"How many songs would you like in your '{name or prompt}' playlist?"),
                    latency_ms=(time.perf_counter() - started) * 1000.0,
                )

        # 2. Approval rule (ADR-010: explicit creates; suggestion asks unless auto_create is on).
        eff_auto = settings.auto_create_playlists if auto_create is None else auto_create
        if not explicit_request and not eff_auto:
            return PlaylistPipelineResult(
                status="needs_approval",
                name=name or prompt[:60],
                size_requested=effective_size,
                message=(
                    f"Would you like me to create a {effective_size}-song playlist for '{prompt}'?"
                ),
                latency_ms=(time.perf_counter() - started) * 1000.0,
            )

        eff_new_songs = (
            settings.new_songs_enabled if new_songs_enabled is None else new_songs_enabled
        )
        playlist_name = (name or prompt.strip()[:50] or "Sumo Playlist").strip()

        # 3. Load taste snapshot & dislikes (provider-independent SQLite).
        snapshot = self._memory.get_latest_taste_snapshot()
        if snapshot is None and self._taste_builder is not None:
            snapshot = self._taste_builder.get_or_rebuild()
        familiar_uris = set(snapshot.summary.familiar_track_uris) if snapshot else set()
        taste_text = snapshot.summary_text if snapshot else ""
        dislikes = self._memory.get_dislikes()

        # 4. Propose candidate songs via LLM.
        candidates = self._propose_candidates(
            prompt=prompt,
            target_count=effective_size,
            new_songs_enabled=eff_new_songs,
            taste_text=taste_text,
            dislikes=dislikes,
        )

        # 5. Resolve, dedupe, filter dislikes, apply new-songs toggle.
        seen_uris: set[str] = set()
        seen_keys: set[str] = set()
        resolved: list[ResolvedTrackSummary] = []
        dropped: list[str] = []
        unresolved = 0
        duplicates = 0
        dislikes_filtered = 0

        try:
            for cand in candidates:
                if len(resolved) >= effective_size:
                    break
                track = self._resolve_candidate(cand)
                label = f"{cand.title} - {cand.artist}".strip(" -")
                if track is None:
                    unresolved += 1
                    dropped.append(f"unresolved: {label}")
                    continue
                if _matches_dislike(track, dislikes):
                    dislikes_filtered += 1
                    dropped.append(f"disliked: {track.name}")
                    continue
                is_familiar = track.uri in familiar_uris
                if not eff_new_songs and familiar_uris and not is_familiar:
                    dropped.append(f"discovery_disabled: {track.name}")
                    continue
                primary_artist = track.artists[0].name if track.artists else ""
                key = _norm_key(track.name, primary_artist)
                if track.uri in seen_uris or key in seen_keys:
                    duplicates += 1
                    dropped.append(f"duplicate: {track.name}")
                    continue
                seen_uris.add(track.uri)
                seen_keys.add(key)
                resolved.append(
                    ResolvedTrackSummary(
                        uri=track.uri,
                        name=track.name,
                        artists=tuple(a.name for a in track.artists),
                        is_familiar=is_familiar,
                    )
                )
        except SpotifyError as exc:
            return PlaylistPipelineResult(
                status="error",
                name=playlist_name,
                size_requested=effective_size,
                candidates_proposed=len(candidates),
                unresolved_count=unresolved,
                duplicates_removed=duplicates,
                dislikes_filtered=dislikes_filtered,
                new_songs_enabled=eff_new_songs,
                dropped_candidates=tuple(dropped),
                latency_ms=(time.perf_counter() - started) * 1000.0,
                error_code=exc.code,
                message=exc.message,
            )

        sample = tuple(
            f"{t.name} by {', '.join(t.artists)}" if t.artists else t.name for t in resolved[:5]
        )

        if not resolved:
            return PlaylistPipelineResult(
                status="empty",
                name=playlist_name,
                size_requested=effective_size,
                candidates_proposed=len(candidates),
                unresolved_count=unresolved,
                duplicates_removed=duplicates,
                dislikes_filtered=dislikes_filtered,
                new_songs_enabled=eff_new_songs,
                dropped_candidates=tuple(dropped),
                latency_ms=(time.perf_counter() - started) * 1000.0,
                message=(
                    f"Couldn't resolve any matching Spotify tracks for '{playlist_name}' "
                    f"({unresolved} unresolved). No playlist was created."
                ),
            )

        if dry_run:
            return PlaylistPipelineResult(
                status="preview",
                name=playlist_name,
                size_requested=effective_size,
                tracks_added=len(resolved),
                candidates_proposed=len(candidates),
                unresolved_count=unresolved,
                duplicates_removed=duplicates,
                dislikes_filtered=dislikes_filtered,
                new_songs_enabled=eff_new_songs,
                sample_tracks=sample,
                resolved_tracks=tuple(resolved),
                dropped_candidates=tuple(dropped),
                latency_ms=(time.perf_counter() - started) * 1000.0,
                message=f"Preview ready for '{playlist_name}': {len(resolved)}/{effective_size}.",
            )

        # 6. Create playlist and add tracks in chunks (locked SpotifyClient handles 100-URI chunks).
        try:
            created = self._spotify.create_playlist(
                playlist_name,
                description=f"Created by Sumo for: {prompt}",
                public=public,
            )
            uris = [t.uri for t in resolved]
            self._spotify.add_to_playlist(created.id, uris)
        except SpotifyError as exc:
            return PlaylistPipelineResult(
                status="error",
                name=playlist_name,
                size_requested=effective_size,
                candidates_proposed=len(candidates),
                unresolved_count=unresolved,
                duplicates_removed=duplicates,
                dislikes_filtered=dislikes_filtered,
                new_songs_enabled=eff_new_songs,
                dropped_candidates=tuple(dropped),
                latency_ms=(time.perf_counter() - started) * 1000.0,
                error_code=exc.code,
                message=exc.message,
            )

        self._memory.record_playlist(
            spotify_playlist_id=created.id,
            name=created.name,
            prompt=prompt,
            size_requested=effective_size,
            tracks_added=len(resolved),
            new_songs_enabled=eff_new_songs,
            dropped_candidates=dropped,
            status="created",
        )
        msg = (
            f"Created playlist '{created.name}' with {len(resolved)} of {effective_size} "
            f"requested songs ({unresolved} failed to resolve). "
            f"Sample: {'; '.join(sample[:3])}."
        )
        return PlaylistPipelineResult(
            status="created",
            name=created.name,
            playlist_id=created.id,
            playlist_url=created.external_url,
            size_requested=effective_size,
            tracks_added=len(resolved),
            candidates_proposed=len(candidates),
            unresolved_count=unresolved,
            duplicates_removed=duplicates,
            dislikes_filtered=dislikes_filtered,
            new_songs_enabled=eff_new_songs,
            sample_tracks=sample,
            resolved_tracks=tuple(resolved),
            dropped_candidates=tuple(dropped),
            latency_ms=(time.perf_counter() - started) * 1000.0,
            message=msg,
        )
