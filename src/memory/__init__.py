"""Public exports for Sumo's provider-independent SQLite memory layer."""

from src.memory.db import (
    DEFAULT_EMBEDDING_DIMENSIONS,
    DEFAULT_EMBEDDING_MODEL_ID,
    apply_migrations,
    get_schema_version,
    open_database,
)
from src.memory.embeddings import (
    EmbeddingError,
    EmbeddingProvider,
    FakeEmbeddingProvider,
    OllamaEmbeddingProvider,
)
from src.memory.models import (
    CommandLogEntry,
    ConfidenceLevel,
    ConversationMessage,
    MemoryNote,
    MemorySettings,
    PlaylistRecord,
    Preference,
    PreferenceCategory,
    RetrievedMemory,
    TasteSnapshot,
    TasteSummary,
)
from src.memory.retrieval import MemoryRetriever
from src.memory.service import MemoryService
from src.memory.taste import TasteProfileBuilder
from src.memory.vector_store import SqliteVecStore

__all__ = [
    "DEFAULT_EMBEDDING_DIMENSIONS",
    "DEFAULT_EMBEDDING_MODEL_ID",
    "CommandLogEntry",
    "ConfidenceLevel",
    "ConversationMessage",
    "EmbeddingError",
    "EmbeddingProvider",
    "FakeEmbeddingProvider",
    "MemoryNote",
    "MemoryRetriever",
    "MemoryService",
    "MemorySettings",
    "OllamaEmbeddingProvider",
    "PlaylistRecord",
    "Preference",
    "PreferenceCategory",
    "RetrievedMemory",
    "SqliteVecStore",
    "TasteProfileBuilder",
    "TasteSnapshot",
    "TasteSummary",
    "apply_migrations",
    "get_schema_version",
    "open_database",
]
