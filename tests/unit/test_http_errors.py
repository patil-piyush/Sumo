"""Unit tests for HTTP error taxonomy mapping, 401 refresh retry, and 429 rate limits."""

from __future__ import annotations

import httpx
import pytest

from src.spotify.auth import SpotifyAuth
from src.spotify.errors import (
    ForbiddenError,
    NetworkError,
    NoActiveDeviceError,
    NotFoundError,
    PremiumRequiredError,
    QuotaExceededError,
    RateLimitError,
    RestrictionViolatedError,
    ServerError,
    SpotifyError,
    UnauthorizedError,
)
from src.spotify.http import SpotifyHttpClient
from src.spotify.models import TokenData
from src.spotify.token_store import InMemoryTokenStore


def _make_client(
    handler: object,
    *,
    initial_token: TokenData | None = None,
    sleep_log: list[float] | None = None,
    max_retries: int = 3,
    max_backoff: float = 10.0,
    max_retry_after: float = 30.0,
) -> SpotifyHttpClient:
    token = initial_token or TokenData(
        access_token="tok_valid",
        refresh_token="ref_valid",
        expires_at=9999.0,
    )
    store = InMemoryTokenStore(initial=token)
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    http = httpx.Client(transport=transport)
    auth = SpotifyAuth(
        client_id="cid_123",
        redirect_uri="http://127.0.0.1:8765/callback",
        token_store=store,
        http_client=http,
        clock=lambda: 1000.0,
    )
    return SpotifyHttpClient(
        auth,
        http_client=http,
        max_rate_limit_retries=max_retries,
        max_backoff_seconds=max_backoff,
        max_retry_after_seconds=max_retry_after,
        sleep=(lambda s: sleep_log.append(s)) if sleep_log is not None else (lambda _s: None),
    )


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (401, {"error": {"status": 401, "message": "Invalid access token"}}, UnauthorizedError),
        (
            403,
            {"error": {"status": 403, "message": "Premium required", "reason": "PREMIUM_REQUIRED"}},
            PremiumRequiredError,
        ),
        (
            403,
            {"error": {"status": 403, "message": "Insufficient scope"}},
            ForbiddenError,
        ),
        (
            403,
            {
                "error": {
                    "status": 403,
                    "message": "Player command failed: Restriction violated",
                    "reason": "UNKNOWN",
                }
            },
            RestrictionViolatedError,
        ),
        (
            404,
            {"error": {"status": 404, "message": "No active device", "reason": "NO_ACTIVE_DEVICE"}},
            NoActiveDeviceError,
        ),
        (404, {"error": {"status": 404, "message": "Not found"}}, NotFoundError),
        (
            429,
            {"error": {"status": 429, "message": "Quota exceeded", "reason": "QUOTA_EXCEEDED"}},
            QuotaExceededError,
        ),
        (502, {"error": {"status": 502, "message": "Bad gateway"}}, ServerError),
    ],
)
def test_error_taxonomy_mapping(
    status: int,
    body: dict[str, object],
    expected: type[SpotifyError],
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "accounts.spotify.com":
            return httpx.Response(400, json={"error": "invalid_grant"})
        return httpx.Response(status, json=body)

    client = _make_client(handler)
    with pytest.raises(expected) as exc_info:
        client.request("GET", "/me/player")
    assert exc_info.value.message  # user-readable non-empty message


def test_401_triggers_single_refresh_and_retries_successfully() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.host == "accounts.spotify.com":
            return httpx.Response(
                200,
                json={"access_token": "tok_new", "expires_in": 3600, "token_type": "Bearer"},
            )
        calls += 1
        if request.headers["Authorization"] == "Bearer tok_valid":
            return httpx.Response(401, json={"error": {"status": 401, "message": "expired"}})
        assert request.headers["Authorization"] == "Bearer tok_new"
        return httpx.Response(200, json={"ok": True})

    client = _make_client(handler)
    assert client.request("GET", "/me/playlists") == {"ok": True}
    assert calls == 2


def test_429_honors_retry_after_with_capped_backoff() -> None:
    attempts = 0
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        if attempts == 2:
            return httpx.Response(429, headers={"Retry-After": "15"})  # capped to 5s
        return httpx.Response(200, json={"done": True})

    client = _make_client(handler, sleep_log=sleeps, max_backoff=5.0, max_retry_after=30.0)
    assert client.request("GET", "/search") == {"done": True}
    assert sleeps == [2.0, 5.0]


def test_429_raises_rate_limit_when_retry_after_exceeds_cap() -> None:
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "120"})

    client = _make_client(handler, sleep_log=sleeps, max_retry_after=30.0)
    with pytest.raises(RateLimitError, match="120s"):
        client.request("GET", "/search")
    assert sleeps == []


def test_429_quota_exceeded_does_not_retry() -> None:
    attempts = 0
    sleeps: list[float] = []

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(
            429,
            json={
                "error": {"status": 429, "message": "Quota exceeded", "reason": "QUOTA_EXCEEDED"}
            },
            headers={"Retry-After": "1"},
        )

    client = _make_client(handler, sleep_log=sleeps)
    with pytest.raises(QuotaExceededError):
        client.request("GET", "/search")
    assert attempts == 1
    assert sleeps == []


def test_network_error_is_mapped() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    client = _make_client(handler)
    with pytest.raises(NetworkError):
        client.request("GET", "/me/player/devices")


def test_restriction_violated_is_not_forbidden_and_preserves_reason() -> None:
    assert not issubclass(RestrictionViolatedError, ForbiddenError)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={
                "error": {
                    "status": 403,
                    "message": "Player command failed: Restriction violated",
                    "reason": "skipping_prev_disallowed",
                }
            },
        )

    client = _make_client(handler)
    with pytest.raises(RestrictionViolatedError) as exc_info:
        client.request("POST", "/me/player/previous")
    assert exc_info.value.code == "restriction_violated"
    assert exc_info.value.restriction_reason == "skipping_prev_disallowed"
    assert "skipping_prev_disallowed" in exc_info.value.message
