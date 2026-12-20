"""Phase 3 memory and playlist-generation tool wrappers (thin, typed, testable)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from src.agent.playlist_pipeline import PlaylistPipeline
from src.agent.tools import ToolResult, ToolSpec, _def_from_model, _validate
from src.memory import (
    EmbeddingError,
    EmbeddingProvider,
    MemoryService,
    PreferenceCategory,
    SqliteVecStore,
    TasteProfileBuilder,
)


class RememberPreferenceInput(BaseModel):
    category: PreferenceCategory = Field(
        description="Preference category: language, genre, artist, habit, dislike, or other."
    )
    content: str = Field(min_length=1, description="Explicit preference or dislike text.")


class RecallInput(BaseModel):
    query: str = Field(min_length=1, description="What past preference or note to look up.")
    k: int = Field(default=3, ge=1, le=10)


class TasteSummaryInput(BaseModel):
    rebuild: bool = Field(
        default=False, description="Force rebuilding the taste profile from Spotify data."
    )


class CreatePlaylistInput(BaseModel):
    prompt: str = Field(min_length=1, description="Mood, genre, activity, or taste description.")
    size: int | None = Field(
        default=None,
        ge=1,
        le=100,
        description="Desired number of songs. Omit if the user did not specify one.",
    )
    name: str | None = Field(default=None, description="Optional playlist title.")
    explicit_request: bool = Field(
        default=True,
        description="True when user explicitly asked to create a playlist; False for suggestions.",
    )
    new_songs_enabled: bool | None = Field(
        default=None,
        description="Override ADR-012 new-songs toggle if the user asked for familiar/new only.",
    )
    public: bool = Field(default=False)


def build_memory_and_playlist_tools(
    *,
    memory: MemoryService,
    taste_builder: TasteProfileBuilder | None = None,
    vector_store: SqliteVecStore | None = None,
    embedder: EmbeddingProvider | None = None,
    playlist_pipeline: PlaylistPipeline | None = None,
) -> dict[str, ToolSpec]:
    """Build Phase 3 tool specs for memory recall/write, taste summary, and playlist creation."""

    def remember_preference(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("remember_preference", RememberPreferenceInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        try:
            pref = memory.add_preference(parsed.category, parsed.content, source="user_stated")
            note = memory.add_note(
                f"{parsed.category}: {parsed.content}",
                tags=(parsed.category, "preference"),
                embedding_model_id=embedder.model_id if embedder else None,
            )
            if vector_store is not None and embedder is not None:
                try:
                    vec = embedder.embed([note.text])[0]
                    vector_store.upsert(note.id, vec, model_id=embedder.model_id)
                except EmbeddingError, ValueError:
                    pass
        except ValueError as exc:
            return ToolResult(
                ok=False,
                tool_name="remember_preference",
                error_code="invalid_arguments",
                message=str(exc),
            )
        return ToolResult(
            ok=True,
            tool_name="remember_preference",
            data={"preference_id": pref.id, "category": pref.category, "content": pref.content},
            message=f"Remembered {pref.category} preference: {pref.content}.",
        )

    def recall(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("recall", RecallInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        hits: list[dict[str, Any]] = []
        if vector_store is not None and embedder is not None:
            try:
                q_vec = embedder.embed([parsed.query])[0]
                for item in vector_store.search(q_vec, k=parsed.k):
                    hits.append(
                        {
                            "note_id": item.note_id,
                            "text": item.text,
                            "tags": list(item.tags),
                            "distance": round(item.distance, 4),
                        }
                    )
            except EmbeddingError, ValueError:
                pass
        if not hits:
            q_low = parsed.query.lower()
            for pref in memory.list_preferences(active_only=True):
                if q_low in pref.content.lower() or q_low in pref.category.lower():
                    hits.append(
                        {"text": f"{pref.category}: {pref.content}", "source": "preference"}
                    )
        return ToolResult(
            ok=True,
            tool_name="recall",
            data={"matches": hits, "count": len(hits)},
            message=f"Found {len(hits)} relevant memory note(s)." if hits else "No matching notes.",
        )

    def get_taste_summary(raw: dict[str, Any]) -> ToolResult:
        parsed = _validate("get_taste_summary", TasteSummaryInput, raw)
        if isinstance(parsed, ToolResult):
            return parsed
        snapshot = (
            taste_builder.get_or_rebuild(force=parsed.rebuild)
            if taste_builder is not None
            else memory.get_latest_taste_snapshot()
        )
        if snapshot is None:
            return ToolResult(
                ok=True,
                tool_name="get_taste_summary",
                data={"confidence": "low", "summary_text": ""},
                message="No taste profile has been built yet.",
            )
        return ToolResult(
            ok=True,
            tool_name="get_taste_summary",
            data=snapshot.summary.model_dump(mode="json"),
            message=snapshot.summary_text,
        )

    specs: list[ToolSpec] = [
        ToolSpec(
            definition=_def_from_model(
                "remember_preference",
                "Store a user-stated music preference, habit, language, or dislike.",
                RememberPreferenceInput,
            ),
            handler=remember_preference,
            errors=("invalid_arguments",),
        ),
        ToolSpec(
            definition=_def_from_model(
                "recall",
                "Search stored memory notes and preferences relevant to a query.",
                RecallInput,
            ),
            handler=recall,
            errors=("invalid_arguments",),
        ),
        ToolSpec(
            definition=_def_from_model(
                "get_taste_summary",
                "Get the user's structured music taste profile and confidence level.",
                TasteSummaryInput,
            ),
            handler=get_taste_summary,
            errors=("invalid_arguments",),
        ),
    ]

    if playlist_pipeline is not None:

        def create_playlist(raw: dict[str, Any]) -> ToolResult:
            parsed = _validate("create_playlist", CreatePlaylistInput, raw)
            if isinstance(parsed, ToolResult):
                return parsed
            res = playlist_pipeline.generate(
                parsed.prompt,
                size=parsed.size,
                explicit_request=parsed.explicit_request,
                name=parsed.name,
                new_songs_enabled=parsed.new_songs_enabled,
                public=parsed.public,
            )
            ok = res.status in {"created", "preview", "needs_size", "needs_approval"}
            return ToolResult(
                ok=ok,
                tool_name="create_playlist",
                data=res.model_dump(mode="json"),
                error_code=res.error_code,
                message=res.message,
            )

        specs.append(
            ToolSpec(
                definition=_def_from_model(
                    "create_playlist",
                    "Generate and create a Spotify playlist from a mood, prompt, or taste.",
                    CreatePlaylistInput,
                ),
                handler=create_playlist,
                errors=(
                    "invalid_arguments",
                    "unauthorized",
                    "forbidden",
                    "rate_limited",
                    "quota_exceeded",
                    "server_error",
                    "network_error",
                ),
            )
        )

    return {spec.definition.name: spec for spec in specs}
