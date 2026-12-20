"""Error taxonomy for Spotify integration with user-readable messages."""

from __future__ import annotations


class SpotifyError(Exception):
    """Base error for all Spotify integration failures."""

    code: str = "spotify_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        reason: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.reason = reason
        self.retry_after = retry_after

    def __str__(self) -> str:
        return self.message


class UnauthorizedError(SpotifyError):
    """Raised when credentials are missing, expired, or rejected (re-login required)."""

    code = "unauthorized"

    def __init__(
        self,
        message: str = "Your Spotify session expired or was revoked. Please log in again.",
        *,
        status_code: int | None = 401,
        reason: str | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, reason=reason)


class PremiumRequiredError(SpotifyError):
    """Raised when an action requires an active Spotify Premium subscription."""

    code = "premium_required"

    def __init__(
        self,
        message: str = (
            "Spotify Premium is required for playback control and Development Mode apps. "
            "Check that your account's Premium subscription is active."
        ),
        *,
        status_code: int | None = 403,
        reason: str | None = "PREMIUM_REQUIRED",
    ) -> None:
        super().__init__(message, status_code=status_code, reason=reason)


class NoActiveDeviceError(SpotifyError):
    """Raised when no active or usable Spotify Connect device is available."""

    code = "no_active_device"

    def __init__(
        self,
        message: str = (
            "No active Spotify device found. Open the Spotify app on your laptop "
            "(or another device) and start playback once to wake it."
        ),
        *,
        available_devices: tuple[str, ...] = (),
        status_code: int | None = 404,
        reason: str | None = "NO_ACTIVE_DEVICE",
    ) -> None:
        if available_devices and "Available devices:" not in message:
            message = f"{message} Available devices: {', '.join(available_devices)}."
        super().__init__(message, status_code=status_code, reason=reason)
        self.available_devices = available_devices


class NotFoundError(SpotifyError):
    """Raised when a requested track, playlist, or resource does not exist."""

    code = "not_found"

    def __init__(
        self,
        message: str = "The requested Spotify item could not be found.",
        *,
        status_code: int | None = 404,
        reason: str | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, reason=reason)


class ForbiddenError(SpotifyError):
    """Raised when Spotify denies access (restricted endpoint, scope, or non-owned playlist)."""

    code = "forbidden"

    def __init__(
        self,
        message: str = (
            "Spotify denied access to this action or endpoint. "
            "In Development Mode, some endpoints are restricted and playlist edits "
            "only work on playlists you own or collaborate on."
        ),
        *,
        status_code: int | None = 403,
        reason: str | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, reason=reason)


class RestrictionViolatedError(SpotifyError):
    """Raised when a player command violates Spotify's current playback state rules.

    This is NOT a permission/scope failure (e.g. pausing when already paused, resuming
    when already playing, or skipping previous with no track history).
    """

    code = "restriction_violated"

    def __init__(
        self,
        message: str = "Spotify cannot perform that playback action in the current state.",
        *,
        restriction_reason: str | None = None,
        status_code: int | None = 403,
        reason: str | None = None,
    ) -> None:
        if restriction_reason and restriction_reason not in message:
            message = f"{message} (reason: {restriction_reason})"
        super().__init__(
            message,
            status_code=status_code,
            reason=reason or restriction_reason or "RESTRICTION_VIOLATED",
        )
        self.restriction_reason = restriction_reason


class RateLimitError(SpotifyError):
    """Raised when Spotify returns 429 Too Many Requests after retries or cap."""

    code = "rate_limited"

    def __init__(
        self,
        message: str = "Spotify rate-limited the request. Please wait a moment and try again.",
        *,
        status_code: int | None = 429,
        reason: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        if retry_after is not None and "Retry after" not in message:
            message = f"{message} (Retry after {retry_after:.0f}s.)"
        super().__init__(
            message,
            status_code=status_code,
            reason=reason,
            retry_after=retry_after,
        )


class QuotaExceededError(SpotifyError):
    """Raised when the developer account's shared Spotify API quota is exhausted."""

    code = "quota_exceeded"

    def __init__(
        self,
        message: str = (
            "Your Spotify Developer account quota has been exceeded. "
            "Pause requests and wait before trying again."
        ),
        *,
        status_code: int | None = 429,
        reason: str | None = "QUOTA_EXCEEDED",
        retry_after: float | None = None,
    ) -> None:
        super().__init__(
            message,
            status_code=status_code,
            reason=reason,
            retry_after=retry_after,
        )


class ServerError(SpotifyError):
    """Raised when Spotify returns a 5xx server error."""

    code = "server_error"

    def __init__(
        self,
        message: str = "Spotify had a temporary server error. Please try again shortly.",
        *,
        status_code: int | None = 500,
        reason: str | None = None,
    ) -> None:
        super().__init__(message, status_code=status_code, reason=reason)


class NetworkError(SpotifyError):
    """Raised on network timeouts or connection errors while contacting Spotify."""

    code = "network_error"

    def __init__(
        self,
        message: str = "Could not reach Spotify. Check your internet connection and try again.",
        *,
        reason: str | None = None,
    ) -> None:
        super().__init__(message, status_code=None, reason=reason)
