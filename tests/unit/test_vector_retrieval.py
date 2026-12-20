"""Unit tests for sqlite-vec vector store, re-embedding migration, and retrieval budget."""

from __future__ import annotations

import httpx
import pytest

from src.memory import (
    EmbeddingError,
    FakeEmbeddingProvider,
    MemoryRetriever,
    MemoryService,
    OllamaEmbeddingProvider,
    SqliteVecStore,
    open_database,
)


def test_sqlite_vec_upsert_search_delete_and_reembed() -> None:
    conn = open_database(":memory:", load_vec=True)
    memory = MemoryService(conn)
    embedder = FakeEmbeddingProvider(model_id="nomic-embed-text", dimensions=64)
    store = SqliteVecStore(conn, model_id=embedder.model_id, dimensions=embedder.dimensions)

    n1 = memory.add_note("rainy evening chill acoustic bollywood songs", tags=("mood",))
    n2 = memory.add_note("high energy gym workout metal rock", tags=("activity",))
    vecs = embedder.embed([n1.text, n2.text])
    store.upsert(n1.id, vecs[0])
    store.upsert(n2.id, vecs[1])

    q = embedder.embed(["chill rainy bollywood"])[0]
    hits = store.search(q, k=2)
    assert hits[0].note_id == n1.id
    assert store.needs_reembed("nomic-embed-text") is False

    # Model change triggers re-embed detection and clean migration.
    assert store.needs_reembed("new-embed-model-v2") is True
    new_embedder = FakeEmbeddingProvider(model_id="new-embed-model-v2", dimensions=32)
    rebuilt = store.reembed_all(new_embedder)
    assert rebuilt == 2
    assert store.dimensions == 32
    assert store.needs_reembed("new-embed-model-v2") is False

    store.delete(n2.id)
    hits_after = store.search(new_embedder.embed(["gym workout"])[0], k=2)
    assert all(h.note_id != n2.id for h in hits_after)
    conn.close()


def test_retrieval_policy_respects_trigger_and_token_budget() -> None:
    conn = open_database(":memory:", load_vec=True)
    memory = MemoryService(conn)
    memory.add_preference("language", "Hindi and Marathi")
    memory.add_preference("dislike", "Death Metal")
    embedder = FakeEmbeddingProvider(dimensions=32)
    store = SqliteVecStore(conn, dimensions=32)
    note = memory.add_note("last time user loved cozy acoustic indie mood playlist")
    store.upsert(note.id, embedder.embed([note.text])[0])

    retriever = MemoryRetriever(
        memory,
        vector_store=store,
        embedder=embedder,
        max_context_chars=180,
    )
    assert retriever.should_recall_semantic("pause the music") is False
    assert retriever.should_recall_semantic("play something like last time") is True

    short_ctx = retriever.build_context("pause the music")
    assert "Note:" not in short_ctx
    assert len(short_ctx) <= 180

    budgeted_ctx = retriever.build_context("play something like last time")
    assert len(budgeted_ctx) <= 180
    conn.close()


def test_ollama_embedding_provider_mocked_and_missing_model() -> None:
    def ok_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        return httpx.Response(200, json={"embeddings": [[0.5, 0.5], [1.0, 0.0]]})

    client = OllamaEmbeddingProvider(
        model_id="nomic-embed-text",
        dimensions=2,
        http_client=httpx.Client(transport=httpx.MockTransport(ok_handler)),
    )
    assert client.embed(["a", "b"]) == [[0.5, 0.5], [1.0, 0.0]]

    def missing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "not found"})

    missing = OllamaEmbeddingProvider(
        http_client=httpx.Client(transport=httpx.MockTransport(missing_handler))
    )
    with pytest.raises(EmbeddingError, match="ollama pull nomic-embed-text"):
        missing.embed(["hello"])
