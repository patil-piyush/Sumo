"""Unit tests for the LangGraph MusicAgent loop and guardrails."""

from __future__ import annotations

from unittest.mock import MagicMock

from src.agent import MusicAgent, build_spotify_tools
from src.providers import ChatResponse, FakeProvider, MalformedToolCallError, ToolCall
from src.spotify import SearchResult, Track


def _agent_with_fake(
    provider: FakeProvider,
    *,
    max_steps: int = 6,
    enable_fast_path: bool = False,
) -> tuple[MusicAgent, MagicMock]:
    sp = MagicMock()
    sp.pause.return_value = True
    sp.search.return_value = SearchResult(
        tracks=(Track(id="t1", uri="spotify:track:t1", name="One More Time"),),
        tracks_total=1,
    )
    tools = build_spotify_tools(sp)
    return (
        MusicAgent(provider, tools, max_steps=max_steps, enable_fast_path=enable_fast_path),
        sp,
    )


def test_agent_executes_tool_and_replies_truthfully() -> None:
    provider = FakeProvider(
        responses=[
            ChatResponse(
                tool_calls=(
                    ToolCall(id="c1", name="playback_control", arguments={"action": "pause"}),
                )
            ),
            ChatResponse(content="Paused your music."),
        ]
    )
    agent, sp = _agent_with_fake(provider)
    result = agent.run_turn("pause")

    assert result.reply == "Paused your music."
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "playback_control"
    assert result.tool_calls[0].result.ok is True
    assert result.halted_reason is None
    sp.pause.assert_called_once()


def test_agent_retries_once_on_malformed_tool_call_then_succeeds() -> None:
    provider = FakeProvider(
        responses=[
            MalformedToolCallError("bad json", provider="fake"),
            ChatResponse(content="Sorry, I couldn't find that song."),
        ]
    )
    agent, _ = _agent_with_fake(provider)
    result = agent.run_turn("play something")

    assert len(provider.calls) == 2
    assert "malformed" in provider.calls[1].messages[-1].content.lower()
    assert result.halted_reason is None
    assert "couldn't find" in result.reply


def test_agent_fails_politely_after_repeated_malformed_tool_calls() -> None:
    provider = FakeProvider(
        responses=[
            MalformedToolCallError("bad 1", provider="fake"),
            MalformedToolCallError("bad 2", provider="fake"),
        ]
    )
    agent, _ = _agent_with_fake(provider)
    result = agent.run_turn("do a thing")

    assert result.halted_reason == "malformed_tool_call"
    assert result.error_code == "malformed_tool_call"
    assert "rephrase" in result.reply.lower()


def test_agent_detects_repeated_tool_call_loop() -> None:
    provider = FakeProvider(
        responses=[
            ChatResponse(
                tool_calls=(
                    ToolCall(id="c1", name="playback_control", arguments={"action": "pause"}),
                )
            ),
            ChatResponse(
                tool_calls=(
                    ToolCall(id="c2", name="playback_control", arguments={"action": "pause"}),
                )
            ),
        ]
    )
    agent, sp = _agent_with_fake(provider)
    result = agent.run_turn("pause forever")

    assert result.halted_reason == "loop_detected"
    assert "repeating" in result.reply.lower()
    assert sp.pause.call_count == 1


def test_agent_enforces_max_steps() -> None:
    provider = FakeProvider(
        responses=[
            ChatResponse(
                tool_calls=(ToolCall(id="c1", name="search_music", arguments={"query": "a"}),)
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="c2", name="search_music", arguments={"query": "b"}),)
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="c3", name="search_music", arguments={"query": "c"}),)
            ),
        ]
    )
    agent, _ = _agent_with_fake(provider, max_steps=2)
    result = agent.run_turn("search lots of things")

    assert result.halted_reason == "max_steps"
    assert result.steps == 2


def test_agent_handles_unknown_tool_gracefully() -> None:
    provider = FakeProvider(
        responses=[
            ChatResponse(tool_calls=(ToolCall(id="c1", name="hack_nasa", arguments={}),)),
            ChatResponse(content="I can only help with Spotify music."),
        ]
    )
    agent, _ = _agent_with_fake(provider)
    result = agent.run_turn("launch a rocket")

    assert result.tool_calls[0].result.ok is False
    assert result.tool_calls[0].result.error_code == "unknown_tool"
    assert "only help with Spotify music" in result.reply
