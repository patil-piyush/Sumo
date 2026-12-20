"""Unit tests for Spotify PKCE authentication, token refresh, and forced re-login."""

from __future__ import annotations

import base64
import hashlib
import json
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from src.spotify.auth import (
    SpotifyAuth,
    build_authorize_url,
    build_code_challenge,
    generate_code_verifier,
)
from src.spotify.errors import NetworkError, UnauthorizedError
from src.spotify.models import TokenData
from src.spotify.token_store import InMemoryTokenStore


def test_pkce_verifier_and_challenge_match_rfc7636() -> None:
    verifier = generate_code_verifier(64)
    assert len(verifier) == 64
    expected = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    assert build_code_challenge(verifier) == expected


def test_build_authorize_url_contains_pkce_params() -> None:
    url = build_authorize_url(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        code_challenge="challenge_xyz",
        state="state_abc",
        scopes=("user-read-playback-state", "user-top-read"),
    )
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    assert parsed.scheme == "https"
    assert parsed.netloc == "accounts.spotify.com"
    assert params["client_id"] == ["cid_123"]
    assert params["response_type"] == ["code"]
    assert params["redirect_uri"] == ["http://127.0.0.1:8765/callback"]
    assert params["code_challenge_method"] == ["S256"]
    assert params["code_challenge"] == ["challenge_xyz"]
    assert params["state"] == ["state_abc"]
    assert params["scope"] == ["user-read-playback-state user-top-read"]
    assert "client_secret" not in params


def test_exchange_code_saves_token_without_client_secret() -> None:
    captured_body: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_body
        captured_body = parse_qs(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={
                "access_token": "acc_1",
                "token_type": "Bearer",
                "refresh_token": "ref_1",
                "scope": "user-top-read",
                "expires_in": 3600,
            },
        )

    store = InMemoryTokenStore()
    auth = SpotifyAuth(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        token_store=store,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: 1000.0,
    )
    token = auth.exchange_code(code="code_abc", code_verifier="ver_" + "a" * 50)
    assert token.access_token == "acc_1"
    assert token.refresh_token == "ref_1"
    assert token.expires_at == 4600.0
    assert store.load() == token
    assert captured_body["grant_type"] == ["authorization_code"]
    assert captured_body["client_id"] == ["cid_123"]
    assert "client_secret" not in captured_body
    assert "acc_1" not in token.redacted_summary()
    assert "ref_1" not in token.redacted_summary()


def test_get_valid_access_token_auto_refreshes_expired_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        params = parse_qs(request.content.decode("utf-8"))
        assert params["grant_type"] == ["refresh_token"]
        assert params["refresh_token"] == ["old_refresh"]
        return httpx.Response(
            200,
            json={
                "access_token": "fresh_access",
                "token_type": "Bearer",
                "expires_in": 3600,
                "scope": "user-top-read",
            },
        )

    store = InMemoryTokenStore(
        initial=TokenData(
            access_token="expired_access",
            refresh_token="old_refresh",
            expires_at=1010.0,
        )
    )
    auth = SpotifyAuth(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        token_store=store,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: 1000.0,  # within 60s leeway -> triggers refresh
    )
    token_str = auth.get_valid_access_token()
    assert token_str == "fresh_access"
    saved = store.load()
    assert saved is not None
    # Keeps old refresh token when Spotify does not rotate it.
    assert saved.refresh_token == "old_refresh"
    assert saved.expires_at == 4600.0


def test_rejected_refresh_token_clears_store_and_forces_relogin() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            content=json.dumps({"error": "invalid_grant", "error_description": "revoked"}),
            headers={"Content-Type": "application/json"},
        )

    store = InMemoryTokenStore(
        initial=TokenData(
            access_token="expired_access",
            refresh_token="revoked_refresh",
            expires_at=500.0,
        )
    )
    auth = SpotifyAuth(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        token_store=store,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: 1000.0,
    )
    with pytest.raises(UnauthorizedError, match="log in again"):
        auth.get_valid_access_token()
    assert store.load() is None


def test_network_error_on_token_exchange() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    auth = SpotifyAuth(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        token_store=InMemoryTokenStore(),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    with pytest.raises(NetworkError, match="authentication server"):
        auth.exchange_code(code="abc", code_verifier="v" * 50)
