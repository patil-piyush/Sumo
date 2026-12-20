"""OS credential store wrapper for Spotify OAuth tokens (via keyring)."""

from __future__ import annotations

import json
from typing import Protocol

import keyring
from keyring.errors import KeyringError, PasswordDeleteError
from pydantic import ValidationError

from src.spotify.models import TokenData

DEFAULT_SERVICE_NAME = "sumo-spotify"
DEFAULT_ACCOUNT_NAME = "oauth-tokens"


class TokenStoreError(RuntimeError):
    """Raised when the OS credential store cannot read, write, or delete tokens."""


class TokenStore(Protocol):
    """Storage interface for OAuth tokens."""

    def load(self) -> TokenData | None: ...

    def save(self, token: TokenData) -> None: ...

    def clear(self) -> None: ...


class KeyringTokenStore:
    """Stores Spotify OAuth tokens in the OS credential store (Windows Credential Manager)."""

    def __init__(
        self,
        service_name: str = DEFAULT_SERVICE_NAME,
        account_name: str = DEFAULT_ACCOUNT_NAME,
    ) -> None:
        self._service_name = service_name
        self._account_name = account_name

    def load(self) -> TokenData | None:
        """Load tokens from the OS credential store, or return None if absent/corrupt."""
        try:
            raw = keyring.get_password(self._service_name, self._account_name)
        except KeyringError as exc:
            raise TokenStoreError(f"Failed to read Spotify tokens from OS keyring: {exc}") from exc

        if not raw:
            return None

        try:
            payload = json.loads(raw)
            return TokenData.model_validate(payload)
        except json.JSONDecodeError, ValidationError:
            return None

    def save(self, token: TokenData) -> None:
        """Persist tokens securely in the OS credential store."""
        payload = json.dumps(token.model_dump(), separators=(",", ":"))
        try:
            keyring.set_password(self._service_name, self._account_name, payload)
        except KeyringError as exc:
            raise TokenStoreError(f"Failed to save Spotify tokens to OS keyring: {exc}") from exc

    def clear(self) -> None:
        """Remove stored Spotify tokens from the OS credential store."""
        try:
            keyring.delete_password(self._service_name, self._account_name)
        except PasswordDeleteError:
            return
        except KeyringError as exc:
            raise TokenStoreError(
                f"Failed to delete Spotify tokens from OS keyring: {exc}"
            ) from exc


class InMemoryTokenStore:
    """In-memory token store for unit tests (never persists to disk)."""

    def __init__(self, initial: TokenData | None = None) -> None:
        self._token = initial

    def load(self) -> TokenData | None:
        return self._token

    def save(self, token: TokenData) -> None:
        self._token = token

    def clear(self) -> None:
        self._token = None
