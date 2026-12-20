"""Normalized error hierarchy for LLM providers (per docs/08)."""

from __future__ import annotations


class ProviderError(Exception):
    """Base error for all LLM provider failures."""

    code: str = "provider_error"

    def __init__(self, message: str, *, provider: str = "", model: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.model = model

    def __str__(self) -> str:
        return self.message


class ProviderUnavailableError(ProviderError):
    """Raised when the provider server/service cannot be reached."""

    code = "provider_unavailable"


class ModelNotFoundError(ProviderError):
    """Raised when the requested model is not available or not pulled locally."""

    code = "model_not_found"


class ProviderTimeoutError(ProviderError):
    """Raised when a provider request exceeds its configured timeout."""

    code = "provider_timeout"


class ProviderRateLimitError(ProviderError):
    """Raised when a provider rate-limits requests."""

    code = "provider_rate_limit"


class ProviderAuthError(ProviderError):
    """Raised when provider authentication fails (for cloud adapters)."""

    code = "provider_auth"


class MalformedToolCallError(ProviderError):
    """Raised when a model emits invalid or unparseable tool call payloads."""

    code = "malformed_tool_call"

    def __init__(
        self,
        message: str,
        *,
        raw_payload: str = "",
        provider: str = "",
        model: str = "",
    ) -> None:
        super().__init__(message, provider=provider, model=model)
        self.raw_payload = raw_payload
