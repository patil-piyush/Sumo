"""Unit tests for OllamaProvider using httpx.MockTransport."""

from __future__ import annotations

import json

import httpx
import pytest

from src.providers import (
    GenerationConfig,
    MalformedToolCallError,
    Message,
    ModelNotFoundError,
    OllamaProvider,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ToolCall,
    ToolDefinition,
)


def _make_provider(handler: object, *, model: str = "qwen3:4b") -> OllamaProvider:
    http = httpx.Client(transport=httpx.MockTransport(handler))  # type: ignore[arg-type]
    return OllamaProvider(
        model=model, host="http://127.0.0.1:11434", num_ctx=4096, http_client=http
    )


def test_health_check_and_list_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}, {"name": "phi4-mini"}]})

    provider = _make_provider(handler)
    assert provider.health_check() is True
    assert provider.list_models() == ["qwen3:4b", "phi4-mini"]


def test_list_models_unreachable_raises_actionable_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    provider = _make_provider(handler)
    assert provider.health_check() is False
    with pytest.raises(ProviderUnavailableError, match="ollama serve"):
        provider.list_models()


def test_chat_serializes_tools_num_ctx_and_parses_tool_calls() -> None:
    captured_body: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_body
        captured_body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "prompt_eval_count": 42,
                "eval_count": 12,
                "message": {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "function": {
                                "name": "search_music",
                                "arguments": {"query": "Tum Hi Ho", "type": "track"},
                            }
                        }
                    ],
                },
            },
        )

    tool = ToolDefinition(
        name="search_music",
        description="Search Spotify catalog.",
        parameters={"type": "object", "properties": {"query": {"type": "string"}}},
    )
    provider = _make_provider(handler)
    resp = provider.chat(
        [
            Message(role="user", content="play Tum Hi Ho"),
            Message(
                role="assistant",
                tool_calls=(ToolCall(id="c0", name="get_now_playing", arguments={}),),
            ),
            Message(role="tool", tool_name="get_now_playing", content='{"ok": true}'),
        ],
        tools=[tool],
        config=GenerationConfig(temperature=0.0, num_ctx=8192, think=False),
    )

    assert captured_body["stream"] is False
    assert captured_body["think"] is False
    options = captured_body["options"]
    assert isinstance(options, dict) and options["num_ctx"] == 8192
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "search_music"
    assert resp.tool_calls[0].arguments == {"query": "Tum Hi Ho", "type": "track"}
    assert resp.prompt_tokens == 42
    assert resp.completion_tokens == 12


def test_chat_missing_model_and_timeout_errors() -> None:
    def missing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model 'qwen3:4b' not found"})

    with pytest.raises(ModelNotFoundError, match="ollama pull qwen3:4b"):
        _make_provider(missing_handler).chat([Message(role="user", content="hi")])

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(ProviderTimeoutError, match="timed out"):
        _make_provider(timeout_handler).chat([Message(role="user", content="hi")])


def test_chat_malformed_tool_call_raises_normalized_error() -> None:
    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "tool_calls": [{"function": {"name": "play", "arguments": "{not-json"}}],
                },
            },
        )

    with pytest.raises(MalformedToolCallError, match="invalid JSON"):
        _make_provider(bad_json_handler).chat([Message(role="user", content="play song")])


def test_chat_strips_leaked_thinking_tags_and_sends_keep_alive() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured
        captured = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "model": "qwen3:4b",
                "message": {
                    "role": "assistant",
                    "content": "Internal reasoning here.\n</think>\n\nMusic paused.",
                },
            },
        )

    provider = _make_provider(handler)
    resp = provider.chat([Message(role="user", content="pause")])
    assert captured["keep_alive"] == "10m"
    assert resp.content == "Music paused."
