"""Test that memory persists unchanged when swapping LLM providers/models (ADR-007, ADR-008)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from src.agent import MusicAgent, build_memory_and_playlist_tools, build_spotify_tools
from src.memory import (
    FakeEmbeddingProvider,
    MemoryRetriever,
    MemoryService,
    SqliteVecStore,
    open_database,
)
from src.providers import ChatResponse, FakeProvider, ToolCall


def test_memory_works_unchanged_after_provider_swap(tmp_path: Path) -> None:
    db_file = tmp_path / "swap_test.db"
    conn = open_database(db_file, load_vec=True)
    memory = MemoryService(conn)
    embedder = FakeEmbeddingProvider(dimensions=32)
    store = SqliteVecStore(conn, dimensions=32)
    retriever = MemoryRetriever(memory, vector_store=store, embedder=embedder)

    sp = MagicMock()
    tools = {
        **build_spotify_tools(sp),
        **build_memory_and_playlist_tools(
            memory=memory,
            vector_store=store,
            embedder=embedder,
        ),
    }

    # Turn 1 with Provider/Model A saves a preference.
    provider_a = FakeProvider(
        responses=[
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="c1",
                        name="remember_preference",
                        arguments={"category": "genre", "content": "Marathi acoustic"},
                    ),
                )
            ),
            ChatResponse(content="Got it, I'll remember Marathi acoustic."),
        ],
        model="qwen3:4b",
    )
    agent_a = MusicAgent(provider_a, tools, memory=memory, retriever=retriever)
    turn_a = agent_a.run_turn("Remember I prefer Marathi acoustic songs")
    assert "Marathi acoustic" in turn_a.reply
    conn.close()

    # Re-open DB and swap to Provider/Model B.
    conn2 = open_database(db_file, load_vec=True)
    memory2 = MemoryService(conn2)
    store2 = SqliteVecStore(conn2, dimensions=32)
    retriever2 = MemoryRetriever(memory2, vector_store=store2, embedder=embedder)
    tools2 = {
        **build_spotify_tools(sp),
        **build_memory_and_playlist_tools(
            memory=memory2,
            vector_store=store2,
            embedder=embedder,
        ),
    }
    provider_b = FakeProvider(
        responses=[ChatResponse(content="Using your Marathi acoustic preference.")],
        model="llama3.2:3b",
    )
    agent_b = MusicAgent(provider_b, tools2, memory=memory2, retriever=retriever2)
    agent_b.run_turn("Make a playlist matching my mood")

    injected_system = provider_b.calls[0].messages[0].content
    assert "Marathi acoustic" in injected_system
    logs = memory2.list_commands(limit=5)
    assert {entry.model for entry in logs} == {"qwen3:4b", "llama3.2:3b"}
    conn2.close()
