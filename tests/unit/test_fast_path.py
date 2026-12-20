"""Unit tests for the deterministic simple-command fast-path router."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.agent import MusicAgent, build_spotify_tools, match_fast_path
from src.providers import FakeProvider


@pytest.mark.parametrize(
    ("utterance", "expected_tool", "expected_args"),
    [
        ("pause", "playback_control", {"action": "pause"}),
        ("Pause the music pls!", "playback_control", {"action": "pause"}),
        ("pauze teh musik pls", "playback_control", {"action": "pause"}),
        ("play", "playback_control", {"action": "resume"}),
        ("Resume playback", "playback_control", {"action": "resume"}),
        ("Skip to the next song", "playback_control", {"action": "next"}),
        ("Go back to the previous track", "playback_control", {"action": "previous"}),
        ("Turn shuffle on", "playback_control", {"action": "shuffle_on"}),
        ("Disable shuffle", "playback_control", {"action": "shuffle_off"}),
        ("set volume to 35 percent", "set_volume", {"mode": "absolute", "value": 35}),
        ("set volme to 40", "set_volume", {"mode": "absolute", "value": 40}),
    ],
)
def test_match_fast_path_simple_commands(
    utterance: str,
    expected_tool: str,
    expected_args: dict[str, object],
) -> None:
    intent = match_fast_path(utterance)
    assert intent is not None
    assert intent.tool_name == expected_tool
    assert intent.arguments == expected_args


@pytest.mark.parametrize(
    "utterance",
    [
        "Play One More Time by Daft Punk",
        "Play my Relaxing English Songs playlist and turn shuffle on",
        "Turn the volume down a bit",
        "What song is playing right now?",
        "What is the weather in Pune?",
        "set volume to 200",
    ],
)
def test_match_fast_path_defers_complex_commands_to_llm(utterance: str) -> None:
    assert match_fast_path(utterance) is None


def test_agent_fast_path_skips_llm_call() -> None:
    sp = MagicMock()
    sp.pause.return_value = True
    provider = FakeProvider()
    agent = MusicAgent(provider, build_spotify_tools(sp), enable_fast_path=True)

    turn = agent.run_turn("Pause the music")
    assert turn.fast_path is True
    assert turn.provider == "fast_path"
    assert turn.tool_calls[0].name == "playback_control"
    assert turn.reply == "Playback paused."
    assert provider.calls == []
    sp.pause.assert_called_once()
