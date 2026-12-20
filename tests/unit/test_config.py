"""Unit tests for configuration loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import DEFAULT_REDIRECT_URI, ConfigError, load_config


def test_load_config_valid_with_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "abcd1234efgh5678ijkl9012mnop3456")
    monkeypatch.delenv("SPOTIFY_REDIRECT_URI", raising=False)
    monkeypatch.delenv("APP_PORT", raising=False)
    monkeypatch.delenv("LOG_LEVEL", raising=False)

    cfg = load_config(env_file=tmp_path / "missing.env")
    assert cfg.spotify_redirect_uri == DEFAULT_REDIRECT_URI
    assert cfg.redirect_host == "127.0.0.1"
    assert cfg.redirect_port == 8765
    assert cfg.redirect_path == "/callback"
    assert cfg.app_port == 8000
    assert cfg.log_level == "INFO"
    assert "abcd1234" not in cfg.masked_client_id()
    assert "abcd1234" not in str(cfg.safe_summary())


def test_load_config_missing_client_id_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("SPOTIFY_CLIENT_ID", raising=False)
    with pytest.raises(ConfigError, match="SPOTIFY_CLIENT_ID is missing"):
        load_config(env_file=tmp_path / "missing.env")


def test_load_config_placeholder_client_id_raises(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "your_spotify_client_id_here")
    with pytest.raises(ConfigError, match="SPOTIFY_CLIENT_ID is missing"):
        load_config(env_file=tmp_path / "missing.env")


def test_load_config_rejects_localhost_redirect(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "valid_client_id_value_1234567890")
    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "http://localhost:8765/callback")
    with pytest.raises(ConfigError, match="localhost"):
        load_config(env_file=tmp_path / "missing.env")


def test_load_config_rejects_loopback_without_port(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "valid_client_id_value_1234567890")
    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1/callback")
    with pytest.raises(ConfigError, match="explicit port"):
        load_config(env_file=tmp_path / "missing.env")


def test_load_config_accepts_ipv6_loopback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "valid_client_id_value_1234567890")
    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "http://[::1]:9000/cb")
    cfg = load_config(env_file=tmp_path / "missing.env")
    assert cfg.redirect_host == "::1"
    assert cfg.redirect_port == 9000
    assert cfg.redirect_path == "/cb"


def test_load_config_accepts_empty_optional_env_vars(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SPOTIFY_CLIENT_ID", "valid_client_id_value_1234567890")
    monkeypatch.setenv("SPOTIFY_REDIRECT_URI", "")
    monkeypatch.setenv("APP_PORT", "")
    monkeypatch.setenv("DATA_DIR", "")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    cfg = load_config(env_file=tmp_path / "missing.env")
    assert cfg.spotify_redirect_uri == DEFAULT_REDIRECT_URI
    assert cfg.app_port == 8000
    assert cfg.data_dir == Path("data")
    assert cfg.log_level == "DEBUG"
