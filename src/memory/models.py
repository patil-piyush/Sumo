"""Typed Pydantic models for Sumo's provider-independent SQLite memory (ADR-007)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

PreferenceCategory = Literal["language", "genre", "artist", "habit", "dislike", "other"]
PlaylistSizePolicy = Literal["ask", "default_15", "default_20"]
ConfidenceLevel = Literal["low", "medium", "high"]
InputMode = Literal["text", "voice"]
Outcome = Literal["success", "failure"]


class MemoryModel(BaseModel):
    """Base immutable model for memory records."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class MemorySettings(MemoryModel):
    """Typed user settings stored in SQLite (no secrets allowed)."""

    new_songs_enabled: bool = Field(
        default=True,
        description="ADR-012: mix in new discovery tracks by default when generating playlists.",
    )
    auto_create_playlists: bool = Field(
        default=False,
        description="ADR-010: allow agent-suggested playlists to be created without asking.",
    )
    default_playlist_size_policy: PlaylistSizePolicy = Field(
        default="ask",
        description="Owner decision: ask for playlist size when the user does not specify one.",
    )


class Preference(MemoryModel):
    """User-visible, deletable music preference or dislike."""

    id: int
    category: PreferenceCategory
    content: str
    source: str = "user_stated"
    created_at: str
    updated_at: str
    active: bool = True


class CommandLogEntry(MemoryModel):
    """Logged turn capturing utterance, provider/model, tool calls, and outcome."""

    id: int
    timestamp: str
    input_mode: InputMode = "text"
    utterance: str
    provider: str
    model: str
    tool_calls: tuple[dict[str, Any], ...] = ()
    outcome: Outcome = "success"
    error_code: str | None = None
    latency_ms: float = 0.0


class ConversationMessage(MemoryModel):
    """Plain-text conversation message stored independently of LLM provider format."""

    id: int
    conversation_id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: str


class TasteSummary(MemoryModel):
    """Structured taste profile summary with explicit confidence for sparse data."""

    top_artists: tuple[str, ...] = ()
    top_tracks: tuple[str, ...] = ()
    familiar_track_uris: tuple[str, ...] = ()
    genres: tuple[str, ...] = ()
    playlist_names: tuple[str, ...] = ()
    recent_track_count: int = 0
    liked_track_count: int = 0
    playlist_count: int = 0
    playlist_item_count: int = 0
    skipped_non_track_items: int = 0
    sources_used: tuple[str, ...] = ()
    confidence: ConfidenceLevel = "low"
    confidence_note: str = ""
    summary_text: str = ""


class TasteSnapshot(MemoryModel):
    """Persisted taste profile snapshot."""

    id: int
    created_at: str
    source_range: str = "combined"
    summary: TasteSummary
    summary_text: str


class PlaylistRecord(MemoryModel):
    """Record of a playlist created or proposed through the playlist pipeline."""

    id: int
    spotify_playlist_id: str | None = None
    name: str
    prompt: str
    size_requested: int
    tracks_added: int = 0
    new_songs_enabled: bool = True
    created_at: str
    dropped_candidates: tuple[str, ...] = ()
    status: str = "created"


class MemoryNote(MemoryModel):
    """Plain-text semantic memory note keyed for re-embedding."""

    id: int
    text: str
    tags: tuple[str, ...] = ()
    created_at: str
    embedding_model_id: str | None = None


class RetrievedMemory(MemoryModel):
    """Single semantic recall result with similarity distance."""

    note_id: int
    text: str
    tags: tuple[str, ...] = ()
    distance: float
