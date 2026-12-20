"""Abstract protocol for pluggable LLM providers (ADR-008)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from src.providers.models import (
    ChatResponse,
    GenerationConfig,
    Message,
    ProviderCapabilities,
    ToolDefinition,
)


class LLMProvider(Protocol):
    """Minimal provider-neutral chat interface with tool-calling support."""

    @property
    def name(self) -> str:
        """Short identifier for this provider (e.g. 'ollama', 'fake')."""
        ...

    @property
    def model(self) -> str:
        """Active model tag used by this provider instance."""
        ...

    @property
    def capabilities(self) -> ProviderCapabilities:
        """Advertised feature flags for this provider."""
        ...

    def chat(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[ToolDefinition] = (),
        config: GenerationConfig | None = None,
    ) -> ChatResponse:
        """Send a normalized conversation and return assistant text and/or tool calls."""
        ...
