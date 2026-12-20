"""Unit tests for provider-neutral models and FakeProvider."""

from __future__ import annotations

from src.providers import (
    ChatResponse,
    FakeProvider,
    GenerationConfig,
    Message,
    ProviderUnavailableError,
    ToolCall,
    ToolDefinition,
)


def test_fake_provider_records_calls_and_replays_queue() -> None:
    tool = ToolDefinition(
        name="pause",
        description="Pause playback.",
        parameters={"type": "object", "properties": {}},
    )
    provider = FakeProvider(
        responses=[
            ChatResponse(
                tool_calls=(ToolCall(id="c1", name="pause", arguments={}),),
                model="fake-1",
            ),
            ChatResponse(content="Paused.", model="fake-1"),
        ],
        model="fake-1",
    )

    cfg = GenerationConfig(temperature=0.0, num_ctx=2048)
    first = provider.chat([Message(role="user", content="pause")], tools=[tool], config=cfg)
    assert first.tool_calls[0].name == "pause"

    second = provider.chat([Message(role="user", content="done")], tools=[tool], config=cfg)
    assert second.content == "Paused."

    # Default response after queue exhausted
    third = provider.chat([Message(role="user", content="hi")])
    assert third.content == "Okay."

    assert len(provider.calls) == 3
    assert provider.calls[0].tool_names == ("pause",)
    assert provider.calls[0].config == cfg


def test_fake_provider_can_raise_scripted_error() -> None:
    provider = FakeProvider(responses=[ProviderUnavailableError("down", provider="fake")])
    try:
        provider.chat([Message(role="user", content="hello")])
    except ProviderUnavailableError as exc:
        assert exc.code == "provider_unavailable"
        assert "down" in exc.message
    else:
        raise AssertionError("Expected ProviderUnavailableError")
