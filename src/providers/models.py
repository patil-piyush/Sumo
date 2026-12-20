"""Provider-neutral message, tool, and response models (per docs/08)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["system", "user", "assistant", "tool"]


class ProviderModel(BaseModel):
    """Base immutable model for provider contracts."""

    model_config = ConfigDict(extra="ignore", frozen=True)


class ToolCall(ProviderModel):
    """Normalized tool call emitted by an assistant model."""

    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolDefinition(ProviderModel):
    """Provider-neutral JSON-schema definition of a callable tool."""

    name: str
    description: str
    parameters: dict[str, Any]


class Message(ProviderModel):
    """Single conversation turn in provider-neutral format."""

    role: Role
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    tool_name: str | None = None


class ProviderCapabilities(ProviderModel):
    """Feature flags advertised by a provider adapter."""

    supports_tool_calling: bool = True
    supports_streaming: bool = False
    supports_structured_output: bool = False
    max_context_tokens: int = 4096


class GenerationConfig(ProviderModel):
    """Normalized generation settings passed per chat call."""

    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    num_ctx: int = Field(default=4096, ge=512, le=131072)
    timeout_seconds: float = Field(default=60.0, gt=0.0)
    max_tokens: int | None = Field(default=None, gt=0)
    think: bool | None = None


class ChatResponse(ProviderModel):
    """Normalized single-turn response returned by any LLM provider."""

    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    model: str = ""
    latency_ms: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
