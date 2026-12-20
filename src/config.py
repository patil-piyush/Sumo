"""Install-time configuration loaded from environment variables and .env defaults."""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

DEFAULT_REDIRECT_URI = "http://127.0.0.1:8765/callback"
PLACEHOLDER_CLIENT_IDS = frozenset({"", "your_spotify_client_id_here", "changeme", "placeholder"})
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1"})


class ConfigError(ValueError):
    """Raised when required application configuration is missing or invalid."""


class AppConfig(BaseSettings):
    """Validated runtime configuration for Sumo."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    spotify_client_id: str = Field(
        default="",
        description="Your own Spotify Developer app Client ID (PKCE, no secret).",
    )
    spotify_redirect_uri: str = Field(
        default=DEFAULT_REDIRECT_URI,
        description="Loopback HTTP IP literal (127.0.0.1 or [::1]) with port, or HTTPS URL.",
    )
    app_port: int = Field(default=8000, ge=1, le=65535)
    data_dir: Path = Field(default=Path("data"))
    log_level: LogLevel = Field(default="INFO")
    ollama_host: str = Field(default="http://127.0.0.1:11434")

    @field_validator("spotify_client_id", mode="before")
    @classmethod
    def _strip_client_id(cls, value: object) -> str:
        return str(value).strip() if value is not None else ""

    @field_validator("spotify_client_id")
    @classmethod
    def _validate_client_id(cls, value: str) -> str:
        if value.lower() in PLACEHOLDER_CLIENT_IDS:
            raise ValueError(
                "SPOTIFY_CLIENT_ID is missing or still set to a placeholder. "
                "Create a Spotify Developer app (Web API), copy its Client ID, "
                "and set SPOTIFY_CLIENT_ID in your local .env file (see .env.example)."
            )
        return value

    @field_validator("spotify_redirect_uri", mode="before")
    @classmethod
    def _default_redirect_uri(cls, value: object) -> str:
        if value is None or str(value).strip() == "":
            return DEFAULT_REDIRECT_URI
        return str(value).strip()

    @field_validator("spotify_redirect_uri")
    @classmethod
    def _validate_redirect_uri(cls, value: str) -> str:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        if host == "localhost":
            raise ValueError(
                "SPOTIFY_REDIRECT_URI must not use 'localhost'. "
                "Spotify requires an explicit loopback IP literal such as "
                "http://127.0.0.1:8765/callback or HTTPS."
            )
        if parsed.scheme == "http":
            if host not in LOOPBACK_HOSTS:
                raise ValueError(
                    "HTTP SPOTIFY_REDIRECT_URI must use loopback IP 127.0.0.1 or [::1]."
                )
            if parsed.port is None:
                raise ValueError(
                    "Loopback SPOTIFY_REDIRECT_URI must include an explicit port "
                    "(e.g. http://127.0.0.1:8765/callback)."
                )
        elif parsed.scheme != "https":
            raise ValueError(
                "SPOTIFY_REDIRECT_URI must use http://127.0.0.1:<port>/... or https://."
            )
        if not parsed.path:
            raise ValueError("SPOTIFY_REDIRECT_URI must include a callback path (e.g. /callback).")
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> str:
        if value is None or str(value).strip() == "":
            return "INFO"
        return str(value).strip().upper()

    @field_validator("app_port", mode="before")
    @classmethod
    def _default_app_port(cls, value: object) -> object:
        if value is None or str(value).strip() == "":
            return 8000
        return value

    @field_validator("data_dir", mode="before")
    @classmethod
    def _default_data_dir(cls, value: object) -> object:
        if value is None or str(value).strip() == "":
            return Path("data")
        return Path(str(value).strip())

    @field_validator("ollama_host", mode="before")
    @classmethod
    def _default_ollama_host(cls, value: object) -> str:
        if value is None or str(value).strip() == "":
            return "http://127.0.0.1:11434"
        return str(value).strip()

    @property
    def redirect_host(self) -> str:
        """Return the validated redirect URI hostname."""
        host = urlparse(self.spotify_redirect_uri).hostname
        if not host:
            raise ConfigError("SPOTIFY_REDIRECT_URI is missing a hostname.")
        return host

    @property
    def redirect_port(self) -> int:
        """Return the validated redirect URI port (loopback HTTP always has one)."""
        port = urlparse(self.spotify_redirect_uri).port
        if port is None:
            return 443 if urlparse(self.spotify_redirect_uri).scheme == "https" else 80
        return port

    @property
    def redirect_path(self) -> str:
        """Return the validated redirect URI path."""
        return urlparse(self.spotify_redirect_uri).path

    def masked_client_id(self) -> str:
        """Return a redacted representation of the Spotify Client ID safe for logs."""
        cid = self.spotify_client_id
        if len(cid) <= 6:
            return "***"
        return f"{cid[:2]}...{cid[-4:]} (len={len(cid)})"

    def safe_summary(self) -> dict[str, str | int]:
        """Return configuration summary with sensitive identifiers redacted."""
        return {
            "spotify_client_id": self.masked_client_id(),
            "spotify_redirect_uri": self.spotify_redirect_uri,
            "app_port": self.app_port,
            "data_dir": str(self.data_dir),
            "log_level": self.log_level,
            "ollama_host": self.ollama_host,
        }


def load_config(env_file: Path | str | None = ".env") -> AppConfig:
    """Load and validate application configuration.

    Raises:
        ConfigError: With a clear user-facing message if validation fails.
    """
    try:
        return AppConfig(_env_file=env_file)  # type: ignore[call-arg]
    except ValidationError as exc:
        messages = [err["msg"].removeprefix("Value error, ") for err in exc.errors()]
        raise ConfigError("Configuration error: " + " | ".join(messages)) from exc
