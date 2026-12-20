"""Central HTTP client for Spotify Web API with auth refresh, retry, and error mapping."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

import httpx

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

logger = logging.getLogger(__name__)

SPOTIFY_API_BASE_URL = "https://api.spotify.com/v1"


def _extract_error_details(response: httpx.Response) -> tuple[str, str]:
    """Extract (message, reason) safely from a Spotify error JSON response."""
    try:
        payload = response.json()
    except ValueError:
        return "", ""

    if not isinstance(payload, dict):
        return "", ""

    err = payload.get("error")
    if isinstance(err, dict):
        return str(err.get("message", "")), str(err.get("reason", ""))
    if isinstance(err, str):
        return err, ""
    return "", ""


def _extract_restriction_reason(message: str, reason: str) -> str | None:
    """Extract the specific disallowed-action reason from a Spotify restriction error."""
    normalized_reason = reason.strip()
    if normalized_reason and normalized_reason.upper() not in {
        "UNKNOWN",
        "RESTRICTION_VIOLATED",
    }:
        return normalized_reason

    marker = "restriction violated:"
    lower = message.lower()
    if marker in lower:
        idx = lower.index(marker) + len(marker)
        tail = message[idx:].strip()
        return tail or None
    return None


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
    except ValueError:
        return None
    return max(0.0, parsed)


def map_http_error(response: httpx.Response) -> SpotifyError:
    """Map an error HTTP response from Spotify Web API into the domain error taxonomy."""
    status = response.status_code
    message, reason = _extract_error_details(response)
    reason_upper = reason.upper()
    message_lower = message.lower()

    if status == 401:
        return UnauthorizedError(status_code=status, reason=reason or None)

    if status == 403:
        if reason_upper == "PREMIUM_REQUIRED" or "premium required" in message_lower:
            return PremiumRequiredError(status_code=status, reason=reason or "PREMIUM_REQUIRED")
        if (
            "restriction violated" in message_lower
            or reason_upper == "RESTRICTION_VIOLATED"
            or "player command failed" in message_lower
        ):
            restriction_reason = _extract_restriction_reason(message, reason)
            return RestrictionViolatedError(
                message or RestrictionViolatedError().message,
                restriction_reason=restriction_reason,
                status_code=status,
                reason=reason or "RESTRICTION_VIOLATED",
            )
        detail = f"Spotify denied access: {message}" if message else ForbiddenError().message
        return ForbiddenError(detail, status_code=status, reason=reason or None)

    if status == 404:
        if (
            reason_upper == "NO_ACTIVE_DEVICE"
            or "no active device" in message_lower
            or "device not found" in message_lower
        ):
            return NoActiveDeviceError(status_code=status, reason=reason or "NO_ACTIVE_DEVICE")
        detail = (
            f"Requested Spotify item not found: {message}" if message else NotFoundError().message
        )
        return NotFoundError(detail, status_code=status, reason=reason or None)

    if status == 429:
        retry_after = _parse_retry_after(response.headers.get("Retry-After"))
        if reason_upper == "QUOTA_EXCEEDED" or "quota exceeded" in message_lower:
            return QuotaExceededError(
                status_code=status,
                reason=reason or "QUOTA_EXCEEDED",
                retry_after=retry_after,
            )
        return RateLimitError(
            status_code=status,
            reason=reason or None,
            retry_after=retry_after,
        )

    if status >= 500:
        return ServerError(status_code=status, reason=reason or None)

    detail = f"Spotify request failed (HTTP {status}): {message or 'unexpected error'}."
    return SpotifyError(detail, status_code=status, reason=reason or None)


class SpotifyHttpClient:
    """Executes authenticated Spotify Web API requests with safe retries and redaction."""

    def __init__(
        self,
        auth: SpotifyAuth,
        *,
        base_url: str = SPOTIFY_API_BASE_URL,
        http_client: httpx.Client | None = None,
        max_rate_limit_retries: int = 3,
        max_backoff_seconds: float = 10.0,
        max_retry_after_seconds: float = 30.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._auth = auth
        self._base_url = base_url.rstrip("/")
        self._owns_client = http_client is None
        self._http = http_client if http_client is not None else httpx.Client(timeout=15.0)
        self._max_rate_limit_retries = max_rate_limit_retries
        self._max_backoff_seconds = max_backoff_seconds
        self._max_retry_after_seconds = max_retry_after_seconds
        self._sleep = sleep

    def close(self) -> None:
        """Close the internal HTTP client if owned by this instance."""
        if self._owns_client:
            self._http.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: Mapping[str, Any] | None = None,
    ) -> Any:
        """Send an authenticated request and return parsed JSON (or None for 204/empty)."""
        url = f"{self._base_url}/{path.lstrip('/')}"
        refreshed_once = False
        rate_limit_attempt = 0

        while True:
            token = self._auth.get_valid_access_token(force_refresh=False)
            headers = {"Authorization": f"Bearer {token}"}
            logger.debug("Spotify %s %s (Authorization: [REDACTED])", method.upper(), path)

            try:
                response = self._http.request(
                    method=method.upper(),
                    url=url,
                    headers=headers,
                    params=params,
                    json=json_body,
                )
            except (httpx.TimeoutException, httpx.RequestError) as exc:
                raise NetworkError(reason=type(exc).__name__) from exc

            if response.status_code == 401 and not refreshed_once:
                refreshed_once = True
                logger.info(
                    "Received 401 on %s %s; attempting one-time token refresh.", method, path
                )
                self._auth.get_valid_access_token(force_refresh=True)
                continue

            if response.status_code == 429:
                mapped = map_http_error(response)
                if isinstance(mapped, QuotaExceededError):
                    raise mapped
                retry_after = mapped.retry_after
                if rate_limit_attempt >= self._max_rate_limit_retries or (
                    retry_after is not None and retry_after > self._max_retry_after_seconds
                ):
                    raise mapped
                exp_backoff = min(self._max_backoff_seconds, float(2**rate_limit_attempt))
                delay = (
                    min(self._max_backoff_seconds, retry_after)
                    if retry_after is not None
                    else exp_backoff
                )
                rate_limit_attempt += 1
                logger.warning(
                    "Spotify 429 on %s %s; sleeping %.2fs (attempt %d/%d).",
                    method.upper(),
                    path,
                    delay,
                    rate_limit_attempt,
                    self._max_rate_limit_retries,
                )
                self._sleep(delay)
                continue

            if response.status_code >= 400:
                raise map_http_error(response)

            if response.status_code == 204 or not response.content.strip():
                return None

            try:
                return response.json()
            except ValueError:
                return None
