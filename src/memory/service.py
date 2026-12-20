"""Clean read/write memory service over SQLite (settings, prefs, logs, snapshots, export)."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from src.memory.models import (
    CommandLogEntry,
    ConversationMessage,
    InputMode,
    MemoryNote,
    MemorySettings,
    Outcome,
    PlaylistRecord,
    Preference,
    PreferenceCategory,
    TasteSnapshot,
    TasteSummary,
)

# Reject accidental secret/token writes into SQLite memory.
_SECRET_LIKE_RE = re.compile(
    r"(?i)(SPOTIFY_CLIENT_SECRET|refresh_token|access_token"
    r"|Bearer\s+[A-Za-z0-9\-._~+/]{20,}"
    r"|\bsk-[A-Za-z0-9]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _guard_no_secrets(text: str) -> None:
    if _SECRET_LIKE_RE.search(text):
        raise ValueError("Refusing to store secrets, tokens, or API keys in Sumo memory.")


class MemoryService:
    """Provider-independent persistence API for settings, preferences, logs, and history."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    # ------------------------------------------------------------------
    # Settings store (defaults: new_songs=True, auto_create=False, size=ask)
    # ------------------------------------------------------------------

    def get_settings(self) -> MemorySettings:
        """Load typed user settings, filling missing keys from defaults."""
        rows = self._conn.execute("SELECT key, value FROM settings").fetchall()
        merged: dict[str, Any] = MemorySettings().model_dump()
        for row in rows:
            key = str(row["key"])
            if key in merged:
                try:
                    merged[key] = json.loads(str(row["value"]))
                except json.JSONDecodeError:
                    continue
        return MemorySettings.model_validate(merged)

    def update_settings(self, **updates: Any) -> MemorySettings:
        """Validate and persist one or more typed setting values."""
        current = self.get_settings().model_dump()
        for key, value in updates.items():
            if key not in current:
                raise ValueError(f"Unknown setting key: {key}")
            if isinstance(value, str):
                _guard_no_secrets(value)
            current[key] = value
        validated = MemorySettings.model_validate(current)
        now = _utc_now()
        for key, value in validated.model_dump().items():
            self._conn.execute(
                """
                INSERT INTO settings(key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (key, json.dumps(value), now),
            )
        self._conn.commit()
        return validated

    # ------------------------------------------------------------------
    # Preferences (user-visible and deletable)
    # ------------------------------------------------------------------

    def add_preference(
        self,
        category: PreferenceCategory,
        content: str,
        *,
        source: str = "user_stated",
    ) -> Preference:
        """Store an explicit user preference or dislike."""
        cleaned = content.strip()
        if not cleaned:
            raise ValueError("Preference content must not be empty.")
        _guard_no_secrets(cleaned)
        now = _utc_now()
        cur = self._conn.execute(
            """
            INSERT INTO preferences(category, content, source, created_at, updated_at, active)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (category, cleaned, source, now, now),
        )
        self._conn.commit()
        pref_id = int(cur.lastrowid or 0)
        return Preference(
            id=pref_id,
            category=category,
            content=cleaned,
            source=source,
            created_at=now,
            updated_at=now,
            active=True,
        )

    def list_preferences(
        self,
        *,
        category: PreferenceCategory | None = None,
        active_only: bool = True,
    ) -> list[Preference]:
        """List stored user preferences, optionally filtered by category."""
        clauses: list[str] = []
        params: list[Any] = []
        if active_only:
            clauses.append("active = 1")
        if category is not None:
            clauses.append("category = ?")
            params.append(category)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM preferences {where} ORDER BY id DESC",
            params,
        ).fetchall()
        return [
            Preference(
                id=int(r["id"]),
                category=r["category"],
                content=str(r["content"]),
                source=str(r["source"]),
                created_at=str(r["created_at"]),
                updated_at=str(r["updated_at"]),
                active=bool(r["active"]),
            )
            for r in rows
        ]

    def delete_preference(self, pref_id: int) -> bool:
        """Hard-delete a preference by ID; return True if a row was removed."""
        cur = self._conn.execute("DELETE FROM preferences WHERE id = ?", (pref_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def get_dislikes(self) -> list[str]:
        """Return active dislike entries for playlist filtering."""
        return [p.content for p in self.list_preferences(category="dislike", active_only=True)]

    # ------------------------------------------------------------------
    # Command log
    # ------------------------------------------------------------------

    def log_command(
        self,
        *,
        utterance: str,
        provider: str,
        model: str,
        tool_calls: Sequence[dict[str, Any]] = (),
        outcome: Outcome = "success",
        error_code: str | None = None,
        latency_ms: float = 0.0,
        input_mode: InputMode = "text",
    ) -> CommandLogEntry:
        """Record a single user turn and outcome (rejects secrets)."""
        _guard_no_secrets(utterance)
        now = _utc_now()
        serialized_tools = json.dumps(list(tool_calls), ensure_ascii=False, default=str)
        _guard_no_secrets(serialized_tools)
        cur = self._conn.execute(
            """
            INSERT INTO command_log(
                timestamp, input_mode, utterance, provider, model,
                tool_calls, outcome, error_code, latency_ms
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now,
                input_mode,
                utterance,
                provider,
                model,
                serialized_tools,
                outcome,
                error_code,
                latency_ms,
            ),
        )
        self._conn.commit()
        return CommandLogEntry(
            id=int(cur.lastrowid or 0),
            timestamp=now,
            input_mode=input_mode,
            utterance=utterance,
            provider=provider,
            model=model,
            tool_calls=tuple(tool_calls),
            outcome=outcome,
            error_code=error_code,
            latency_ms=latency_ms,
        )

    def list_commands(self, *, limit: int = 20) -> list[CommandLogEntry]:
        """Return the most recent logged commands."""
        rows = self._conn.execute(
            "SELECT * FROM command_log ORDER BY id DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
        return [
            CommandLogEntry(
                id=int(r["id"]),
                timestamp=str(r["timestamp"]),
                input_mode=r["input_mode"],
                utterance=str(r["utterance"]),
                provider=str(r["provider"]),
                model=str(r["model"]),
                tool_calls=tuple(json.loads(str(r["tool_calls"]))),
                outcome=r["outcome"],
                error_code=str(r["error_code"]) if r["error_code"] else None,
                latency_ms=float(r["latency_ms"]),
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Conversations & plain-text messages
    # ------------------------------------------------------------------

    def ensure_conversation(self, conversation_id: str) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO conversations(id, started_at) VALUES (?, ?)",
            (conversation_id, _utc_now()),
        )
        self._conn.commit()

    def append_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
    ) -> ConversationMessage:
        if role not in {"user", "assistant"}:
            raise ValueError("Stored conversation role must be 'user' or 'assistant'.")
        _guard_no_secrets(content)
        self.ensure_conversation(conversation_id)
        now = _utc_now()
        cur = self._conn.execute(
            """
            INSERT INTO messages(conversation_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, role, content, now),
        )
        self._conn.commit()
        return ConversationMessage(
            id=int(cur.lastrowid or 0),
            conversation_id=conversation_id,
            role=role,  # type: ignore[arg-type]
            content=content,
            created_at=now,
        )

    def get_messages(
        self,
        conversation_id: str,
        *,
        limit: int = 20,
    ) -> list[ConversationMessage]:
        rows = self._conn.execute(
            """
            SELECT * FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (conversation_id, max(1, limit)),
        ).fetchall()
        items = [
            ConversationMessage(
                id=int(r["id"]),
                conversation_id=str(r["conversation_id"]),
                role=r["role"],
                content=str(r["content"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
        items.reverse()
        return items

    # ------------------------------------------------------------------
    # Taste snapshots
    # ------------------------------------------------------------------

    def save_taste_snapshot(
        self,
        summary: TasteSummary,
        *,
        source_range: str = "combined",
    ) -> TasteSnapshot:
        now = _utc_now()
        summary_json = summary.model_dump_json()
        cur = self._conn.execute(
            """
            INSERT INTO taste_snapshots(created_at, source_range, summary_json, summary_text)
            VALUES (?, ?, ?, ?)
            """,
            (now, source_range, summary_json, summary.summary_text),
        )
        self._conn.commit()
        return TasteSnapshot(
            id=int(cur.lastrowid or 0),
            created_at=now,
            source_range=source_range,
            summary=summary,
            summary_text=summary.summary_text,
        )

    def get_latest_taste_snapshot(self) -> TasteSnapshot | None:
        row = self._conn.execute(
            "SELECT * FROM taste_snapshots ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        summary = TasteSummary.model_validate_json(str(row["summary_json"]))
        return TasteSnapshot(
            id=int(row["id"]),
            created_at=str(row["created_at"]),
            source_range=str(row["source_range"]),
            summary=summary,
            summary_text=str(row["summary_text"]),
        )

    # ------------------------------------------------------------------
    # Playlist records
    # ------------------------------------------------------------------

    def record_playlist(
        self,
        *,
        spotify_playlist_id: str | None,
        name: str,
        prompt: str,
        size_requested: int,
        tracks_added: int,
        new_songs_enabled: bool,
        dropped_candidates: Sequence[str] = (),
        status: str = "created",
    ) -> PlaylistRecord:
        now = _utc_now()
        cur = self._conn.execute(
            """
            INSERT INTO playlists_created(
                spotify_playlist_id, name, prompt, size_requested,
                tracks_added, new_songs_enabled, created_at, dropped_candidates, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                spotify_playlist_id,
                name,
                prompt,
                size_requested,
                tracks_added,
                int(new_songs_enabled),
                now,
                json.dumps(list(dropped_candidates)),
                status,
            ),
        )
        self._conn.commit()
        return PlaylistRecord(
            id=int(cur.lastrowid or 0),
            spotify_playlist_id=spotify_playlist_id,
            name=name,
            prompt=prompt,
            size_requested=size_requested,
            tracks_added=tracks_added,
            new_songs_enabled=new_songs_enabled,
            created_at=now,
            dropped_candidates=tuple(dropped_candidates),
            status=status,
        )

    def list_created_playlists(self, *, limit: int = 20) -> list[PlaylistRecord]:
        rows = self._conn.execute(
            "SELECT * FROM playlists_created ORDER BY id DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
        return [
            PlaylistRecord(
                id=int(r["id"]),
                spotify_playlist_id=r["spotify_playlist_id"],
                name=str(r["name"]),
                prompt=str(r["prompt"]),
                size_requested=int(r["size_requested"]),
                tracks_added=int(r["tracks_added"]),
                new_songs_enabled=bool(r["new_songs_enabled"]),
                created_at=str(r["created_at"]),
                dropped_candidates=tuple(json.loads(str(r["dropped_candidates"]))),
                status=str(r["status"]),
            )
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Memory notes (plain text; vectors stored via SqliteVecStore)
    # ------------------------------------------------------------------

    def add_note(
        self,
        text: str,
        *,
        tags: Sequence[str] = (),
        embedding_model_id: str | None = None,
    ) -> MemoryNote:
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Memory note text must not be empty.")
        _guard_no_secrets(cleaned)
        now = _utc_now()
        norm_tags = tuple(t.strip().lower() for t in tags if t.strip())
        cur = self._conn.execute(
            """
            INSERT INTO memory_notes(text, tags, created_at, embedding_model_id)
            VALUES (?, ?, ?, ?)
            """,
            (cleaned, json.dumps(list(norm_tags)), now, embedding_model_id),
        )
        self._conn.commit()
        return MemoryNote(
            id=int(cur.lastrowid or 0),
            text=cleaned,
            tags=norm_tags,
            created_at=now,
            embedding_model_id=embedding_model_id,
        )

    def list_notes(self) -> list[MemoryNote]:
        rows = self._conn.execute("SELECT * FROM memory_notes ORDER BY id ASC").fetchall()
        return [
            MemoryNote(
                id=int(r["id"]),
                text=str(r["text"]),
                tags=tuple(json.loads(str(r["tags"]))),
                created_at=str(r["created_at"]),
                embedding_model_id=r["embedding_model_id"],
            )
            for r in rows
        ]

    def delete_note(self, note_id: int) -> bool:
        cur = self._conn.execute("DELETE FROM memory_notes WHERE id = ?", (note_id,))
        self._conn.commit()
        return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Export and wipe (privacy controls, docs/07)
    # ------------------------------------------------------------------

    def export_all(self) -> dict[str, Any]:
        """Export all structured memory tables as JSON-serializable dict (no secrets)."""
        latest_snap = self.get_latest_taste_snapshot()
        return {
            "settings": self.get_settings().model_dump(),
            "preferences": [p.model_dump() for p in self.list_preferences(active_only=False)],
            "command_log": [c.model_dump() for c in self.list_commands(limit=1000)],
            "taste_snapshots": [latest_snap.model_dump()] if latest_snap is not None else [],
            "playlists_created": [p.model_dump() for p in self.list_created_playlists(limit=1000)],
            "memory_notes": [n.model_dump() for n in self.list_notes()],
        }

    def wipe_all(self) -> None:
        """Delete all stored user memory rows while keeping schema intact."""
        for table in (
            "embeddings_meta",
            "memory_notes",
            "messages",
            "conversations",
            "command_log",
            "preferences",
            "taste_snapshots",
            "playlists_created",
            "settings",
        ):
            self._conn.execute(f"DELETE FROM {table}")
        self._conn.commit()
