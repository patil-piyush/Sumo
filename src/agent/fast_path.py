"""Deterministic fast-path router for unambiguous simple playback commands.

Bypasses the LLM entirely for simple commands like "pause", "resume", "next",
"previous", shuffle toggles, and exact numeric volume changes, reducing latency
from seconds to tool-call speed (tens of milliseconds locally).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_TRAILING_POLITE = re.compile(r"\s+(?:please|pls|plz|now|for me)$", re.IGNORECASE)
_CLEAN_PUNCT = re.compile(r"[.!?]+$")
_WS = re.compile(r"\s+")

_PAUSE_CMDS = frozenset(
    {
        "pause",
        "pause music",
        "pause the music",
        "pause song",
        "pause the song",
        "pause playback",
        "pause spotify",
        "stop",
        "stop music",
        "stop the music",
        "stop playback",
        "pauze",
        "pauze music",
        "pauze the music",
        "pauze teh musik",
    }
)

_RESUME_CMDS = frozenset(
    {
        "play",
        "resume",
        "resume music",
        "resume the music",
        "resume song",
        "resume the song",
        "resume playback",
        "resume spotify",
        "unpause",
        "continue",
        "continue playing",
        "continue music",
    }
)

_NEXT_CMDS = frozenset(
    {
        "next",
        "next song",
        "next track",
        "skip",
        "skip song",
        "skip the song",
        "skip track",
        "skip this track",
        "skip this song",
        "skip to next",
        "skip to the next song",
        "skip to the next track",
    }
)

_PREV_CMDS = frozenset(
    {
        "previous",
        "prev",
        "previous song",
        "previous track",
        "play previous",
        "play the previous song",
        "play the previous track",
        "go back",
        "go back to the previous track",
        "go back to the previous song",
        "back",
    }
)

_SHUFFLE_ON_CMDS = frozenset(
    {
        "shuffle on",
        "turn shuffle on",
        "turn on shuffle",
        "enable shuffle",
    }
)

_SHUFFLE_OFF_CMDS = frozenset(
    {
        "shuffle off",
        "turn shuffle off",
        "turn off shuffle",
        "disable shuffle",
    }
)

_VOLUME_EXACT_RE = re.compile(
    r"^(?:set\s+)?(?:the\s+)?(?:vol(?:ume|me)|sound)(?:\s+to)?\s+(\d{1,3})(?:\s*(?:%|percent))?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FastPathIntent:
    """Direct tool call matched without invoking the LLM."""

    tool_name: str
    arguments: dict[str, Any]


def _normalize(text: str) -> str:
    cleaned = _CLEAN_PUNCT.sub("", text.strip().lower())
    cleaned = _WS.sub(" ", cleaned)
    cleaned = _TRAILING_POLITE.sub("", cleaned).strip()
    return cleaned


def match_fast_path(user_text: str) -> FastPathIntent | None:
    """Return a FastPathIntent for unambiguous simple commands, or None to use the LLM."""
    norm = _normalize(user_text)
    if not norm:
        return None
    if norm in _PAUSE_CMDS:
        return FastPathIntent("playback_control", {"action": "pause"})
    if norm in _RESUME_CMDS:
        return FastPathIntent("playback_control", {"action": "resume"})
    if norm in _NEXT_CMDS:
        return FastPathIntent("playback_control", {"action": "next"})
    if norm in _PREV_CMDS:
        return FastPathIntent("playback_control", {"action": "previous"})
    if norm in _SHUFFLE_ON_CMDS:
        return FastPathIntent("playback_control", {"action": "shuffle_on"})
    if norm in _SHUFFLE_OFF_CMDS:
        return FastPathIntent("playback_control", {"action": "shuffle_off"})

    vol_match = _VOLUME_EXACT_RE.match(norm)
    if vol_match:
        value = int(vol_match.group(1))
        if 0 <= value <= 100:
            return FastPathIntent("set_volume", {"mode": "absolute", "value": value})

    return None
