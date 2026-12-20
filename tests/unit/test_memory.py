"""Unit tests for SQLite schema, migrations, persistence across restarts, and MemoryService."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.memory import MemoryService, get_schema_version, open_database


def test_settings_defaults_and_persistence_across_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "sumo_memory.db"
    conn1 = open_database(db_file)
    svc1 = MemoryService(conn1)
    assert get_schema_version(conn1) == 1

    defaults = svc1.get_settings()
    assert defaults.new_songs_enabled is True  # ADR-012
    assert defaults.auto_create_playlists is False  # ADR-010
    assert defaults.default_playlist_size_policy == "ask"  # owner decision

    svc1.update_settings(new_songs_enabled=False, auto_create_playlists=True)
    svc1.add_preference("language", "Marathi and Hindi evening mixes")
    svc1.add_preference("dislike", "Justin Bieber")
    svc1.log_command(
        utterance="pause",
        provider="fast_path",
        model="deterministic",
        tool_calls=[{"name": "playback_control", "ok": True}],
        outcome="success",
        latency_ms=0.2,
    )
    conn1.close()

    # Re-open from disk (simulated restart).
    conn2 = open_database(db_file)
    svc2 = MemoryService(conn2)
    settings2 = svc2.get_settings()
    assert settings2.new_songs_enabled is False
    assert settings2.auto_create_playlists is True
    assert len(svc2.list_preferences()) == 2
    assert svc2.get_dislikes() == ["Justin Bieber"]
    assert svc2.list_commands()[0].utterance == "pause"
    conn2.close()


def test_preferences_are_user_visible_and_deletable() -> None:
    conn = open_database(":memory:")
    svc = MemoryService(conn)
    pref = svc.add_preference("artist", "Arijit Singh")
    assert len(svc.list_preferences(category="artist")) == 1
    assert svc.delete_preference(pref.id) is True
    assert svc.delete_preference(pref.id) is False
    assert svc.list_preferences() == []
    conn.close()


def test_secret_guard_rejects_tokens_and_keys() -> None:
    conn = open_database(":memory:")
    svc = MemoryService(conn)
    fake_secret = "SPOTIFY_CLIENT_" + "SECRET=" + ("a" * 20)
    fake_bearer = "Bearer " + ("x" * 30)
    with pytest.raises(ValueError, match="secrets"):
        svc.add_preference("other", fake_secret)
    with pytest.raises(ValueError, match="secrets"):
        svc.add_note(fake_bearer)
    with pytest.raises(ValueError, match="secrets"):
        svc.log_command(
            utterance="my refresh_" + "token is xyz",
            provider="ollama",
            model="qwen3:4b",
        )
    conn.close()


def test_export_and_wipe_all() -> None:
    conn = open_database(":memory:")
    svc = MemoryService(conn)
    svc.add_preference("genre", "synthwave")
    svc.add_note("likes 80s driving tracks", tags=("mood",))
    exported = svc.export_all()
    assert len(exported["preferences"]) == 1
    assert len(exported["memory_notes"]) == 1

    svc.wipe_all()
    assert svc.list_preferences() == []
    assert svc.list_notes() == []
    assert svc.get_settings().new_songs_enabled is True  # reverts to defaults
    conn.close()
