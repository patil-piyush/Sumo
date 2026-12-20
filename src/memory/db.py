"""SQLite database initialization and forward-only versioned migrations (ADR-007, ADR-022)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import sqlite_vec

DEFAULT_EMBEDDING_MODEL_ID = "nomic-embed-text"
DEFAULT_EMBEDDING_DIMENSIONS = 768

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (
        1,
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'user_stated',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE INDEX IF NOT EXISTS idx_preferences_category_active
            ON preferences(category, active);

        CREATE TABLE IF NOT EXISTS command_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            input_mode TEXT NOT NULL DEFAULT 'text',
            utterance TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            tool_calls TEXT NOT NULL DEFAULT '[]',
            outcome TEXT NOT NULL DEFAULT 'success',
            error_code TEXT,
            latency_ms REAL NOT NULL DEFAULT 0.0
        );
        CREATE INDEX IF NOT EXISTS idx_command_log_timestamp
            ON command_log(timestamp);

        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            started_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_messages_conversation
            ON messages(conversation_id, id);

        CREATE TABLE IF NOT EXISTS taste_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            source_range TEXT NOT NULL,
            summary_json TEXT NOT NULL,
            summary_text TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS playlists_created (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            spotify_playlist_id TEXT,
            name TEXT NOT NULL,
            prompt TEXT NOT NULL,
            size_requested INTEGER NOT NULL,
            tracks_added INTEGER NOT NULL DEFAULT 0,
            new_songs_enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            dropped_candidates TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'created'
        );

        CREATE TABLE IF NOT EXISTS memory_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            embedding_model_id TEXT
        );

        CREATE TABLE IF NOT EXISTS embeddings_meta (
            note_id INTEGER PRIMARY KEY,
            embedding_model_id TEXT NOT NULL,
            dimensions INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (note_id) REFERENCES memory_notes(id) ON DELETE CASCADE
        );
        """,
    ),
)


def open_database(db_path: Path | str, *, load_vec: bool = True) -> sqlite3.Connection:
    """Open a SQLite connection with WAL, foreign keys, and optional sqlite-vec extension."""
    path_str = str(db_path)
    if path_str != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if path_str != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    if load_vec:
        conn.enable_load_extension(True)
        try:
            sqlite_vec.load(conn)
        finally:
            conn.enable_load_extension(False)
    apply_migrations(conn)
    return conn


def apply_migrations(conn: sqlite3.Connection) -> int:
    """Apply all pending forward-only schema migrations and return the current schema version."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_version (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """
    )
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()
    current_version = int(row[0]) if row is not None else 0

    for version, sql in MIGRATIONS:
        if version <= current_version:
            continue
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_version(version, applied_at) VALUES (?, datetime('now'))",
            (version,),
        )
        current_version = version

    conn.commit()
    return current_version


def get_schema_version(conn: sqlite3.Connection) -> int:
    """Return the highest applied migration version."""
    row = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()
    return int(row[0]) if row is not None else 0
