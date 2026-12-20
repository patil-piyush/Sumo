"""Token-budgeted retrieval policy deciding what memory enters the LLM prompt per turn."""

from __future__ import annotations

import re

from src.memory.embeddings import EmbeddingError, EmbeddingProvider
from src.memory.service import MemoryService
from src.memory.vector_store import SqliteVecStore

_PAST_OR_STYLE_RE = re.compile(
    r"\b(last time|before|remember|yesterday|like always|usual"
    r"|my style|my taste|recommend|playlist|mood|vibe|prefer)\b",
    re.IGNORECASE,
)


class MemoryRetriever:
    """Selects minimal relevant memory under a strict token/character budget."""

    def __init__(
        self,
        memory: MemoryService,
        *,
        vector_store: SqliteVecStore | None = None,
        embedder: EmbeddingProvider | None = None,
        max_preferences: int = 8,
        max_semantic_hits: int = 3,
        max_context_chars: int = 1200,
    ) -> None:
        self._memory = memory
        self._vector_store = vector_store
        self._embedder = embedder
        self._max_preferences = max_preferences
        self._max_semantic_hits = max_semantic_hits
        self._max_context_chars = max_context_chars

    @property
    def max_context_chars(self) -> int:
        return self._max_context_chars

    def should_recall_semantic(self, user_text: str) -> bool:
        """Retrieve vector notes only when the query references memory, past, or style."""
        return bool(_PAST_OR_STYLE_RE.search(user_text))

    def build_context(self, user_text: str, *, include_semantic: bool | None = None) -> str:
        """Format budgeted memory context string for injection into the system prompt."""
        sections: list[str] = []
        used = 0

        def _try_add(line: str) -> bool:
            nonlocal used
            cost = len(line) + (1 if sections else 0)
            if used + cost > self._max_context_chars:
                return False
            sections.append(line)
            used += cost
            return True

        # 1. Active preferences & dislikes (high priority, concise).
        prefs = self._memory.list_preferences(active_only=True)[: self._max_preferences]
        if prefs:
            pref_text = "; ".join(f"{p.category}: {p.content}" for p in prefs)
            _try_add(f"Preferences: {pref_text}")

        # 2. Compact taste summary (if built).
        snapshot = self._memory.get_latest_taste_snapshot()
        if snapshot is not None and snapshot.summary_text:
            _try_add(f"Taste: {snapshot.summary_text}")

        # 3. Semantic recall only when relevant (or forced).
        do_semantic = (
            self.should_recall_semantic(user_text) if include_semantic is None else include_semantic
        )
        if do_semantic and self._vector_store is not None and self._embedder is not None:
            try:
                query_vec = self._embedder.embed([user_text])[0]
                hits = self._vector_store.search(query_vec, k=self._max_semantic_hits)
                for hit in hits:
                    if not _try_add(f"Note: {hit.text}"):
                        break
            except EmbeddingError, ValueError:
                pass

        return "\n".join(sections)[: self._max_context_chars]
