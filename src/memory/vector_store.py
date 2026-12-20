"""sqlite-vec vector store tied to memory_notes with model-mismatch re-embed support (ADR-022)."""

from __future__ import annotations

import json
import sqlite3
import struct
from collections.abc import Sequence
from datetime import UTC, datetime

from src.memory.db import DEFAULT_EMBEDDING_DIMENSIONS, DEFAULT_EMBEDDING_MODEL_ID
from src.memory.embeddings import EmbeddingProvider
from src.memory.models import RetrievedMemory


def _serialize_f32(vector: Sequence[float]) -> bytes:
    return struct.pack(f"{len(vector)}f", *vector)


class SqliteVecStore:
    """Single-file vector index using sqlite-vec's vec0 virtual table."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        model_id: str = DEFAULT_EMBEDDING_MODEL_ID,
        dimensions: int = DEFAULT_EMBEDDING_DIMENSIONS,
    ) -> None:
        self._conn = conn
        self._model_id = model_id
        self._dimensions = dimensions
        self._ensure_vec_table(dimensions)

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _ensure_vec_table(self, dimensions: int) -> None:
        self._conn.execute(
            f"""
            CREATE VIRTUAL TABLE IF NOT EXISTS memory_vectors USING vec0(
                note_id INTEGER PRIMARY KEY,
                embedding float[{dimensions}] distance_metric=cosine
            );
            """
        )
        self._conn.commit()

    def upsert(self, note_id: int, vector: Sequence[float], *, model_id: str | None = None) -> None:
        """Insert or replace a vector for a memory note and record embedding model metadata."""
        if len(vector) != self._dimensions:
            raise ValueError(
                f"Expected {self._dimensions}-dim vector, got {len(vector)} dimensions."
            )
        active_model = model_id or self._model_id
        now = datetime.now(UTC).isoformat()
        blob = _serialize_f32(vector)
        self._conn.execute("DELETE FROM memory_vectors WHERE note_id = ?", (note_id,))
        self._conn.execute(
            "INSERT INTO memory_vectors(note_id, embedding) VALUES (?, ?)",
            (note_id, blob),
        )
        self._conn.execute(
            """
            INSERT INTO embeddings_meta(note_id, embedding_model_id, dimensions, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(note_id) DO UPDATE SET
                embedding_model_id=excluded.embedding_model_id,
                dimensions=excluded.dimensions,
                updated_at=excluded.updated_at
            """,
            (note_id, active_model, len(vector), now),
        )
        self._conn.execute(
            "UPDATE memory_notes SET embedding_model_id = ? WHERE id = ?",
            (active_model, note_id),
        )
        self._conn.commit()

    def delete(self, note_id: int) -> None:
        """Remove a note's vector and metadata."""
        self._conn.execute("DELETE FROM memory_vectors WHERE note_id = ?", (note_id,))
        self._conn.execute("DELETE FROM embeddings_meta WHERE note_id = ?", (note_id,))
        self._conn.commit()

    def search(self, query_vector: Sequence[float], *, k: int = 3) -> list[RetrievedMemory]:
        """Return up to k nearest memory notes ordered by cosine distance."""
        if len(query_vector) != self._dimensions:
            raise ValueError(
                f"Expected {self._dimensions}-dim query vector, got {len(query_vector)}."
            )
        blob = _serialize_f32(query_vector)
        rows = self._conn.execute(
            """
            SELECT v.note_id, v.distance, n.text, n.tags
            FROM memory_vectors v
            JOIN memory_notes n ON n.id = v.note_id
            WHERE v.embedding MATCH ? AND k = ?
            ORDER BY v.distance
            """,
            (blob, max(1, k)),
        ).fetchall()
        return [
            RetrievedMemory(
                note_id=int(r["note_id"]),
                text=str(r["text"]),
                tags=tuple(json.loads(str(r["tags"]))),
                distance=float(r["distance"]),
            )
            for r in rows
        ]

    def needs_reembed(self, target_model_id: str | None = None) -> bool:
        """Return True if any note lacks a vector or was embedded with a different model."""
        expected = target_model_id or self._model_id
        missing = self._conn.execute(
            """
            SELECT COUNT(*) FROM memory_notes n
            LEFT JOIN embeddings_meta m ON m.note_id = n.id
            WHERE m.note_id IS NULL OR m.embedding_model_id != ? OR m.dimensions != ?
            """,
            (expected, self._dimensions),
        ).fetchone()
        return bool(missing and int(missing[0]) > 0)

    def reembed_all(self, embedder: EmbeddingProvider) -> int:
        """Rebuild the entire vec0 index from plain-text memory_notes (migration path)."""
        if embedder.dimensions != self._dimensions:
            self._conn.execute("DROP TABLE IF EXISTS memory_vectors")
            self._dimensions = embedder.dimensions
            self._ensure_vec_table(self._dimensions)
        self._model_id = embedder.model_id

        rows = self._conn.execute("SELECT id, text FROM memory_notes ORDER BY id ASC").fetchall()
        if not rows:
            return 0
        texts = [str(r["text"]) for r in rows]
        vectors = embedder.embed(texts)
        for row, vec in zip(rows, vectors, strict=True):
            self.upsert(int(row["id"]), vec, model_id=embedder.model_id)
        return len(rows)
