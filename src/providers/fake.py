"""Deterministic fake/mock LLM provider for unit tests and CI golden runs."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from src.providers.models import (
    ChatResponse,
    GenerationConfig,
    Message,
    ProviderCapabilities,
    ToolDefinition,
)

ScriptedStep = ChatResponse | Exception | Callable[[Sequence[Message]], ChatResponse]


@dataclass(frozen=True)
class RecordedCall:
    """Captured arguments from a single FakeProvider.chat() invocation."""

    messages: tuple[Message, ...]
    tool_names: tuple[str, ...]
    config: GenerationConfig | None


class FakeProvider:
    """Scripted provider returning preconfigured responses or raising errors."""

    def __init__(
        self,
        responses: Sequence[ScriptedStep] = (),
        *,
        model: str = "fake-tool-model",
        supports_tool_calling: bool = True,
        default_response: ChatResponse | None = None,
    ) -> None:
        self._queue: list[ScriptedStep] = list(responses)
        self._model = model
        self._capabilities = ProviderCapabilities(
            supports_tool_calling=supports_tool_calling,
            supports_streaming=False,
            supports_structured_output=False,
            max_context_tokens=8192,
        )
        self._default_response = default_response or ChatResponse(
            content="Okay.",
            model=model,
        )
        self.calls: list[RecordedCall] = []

    @property
    def name(self) -> str:
        return "fake"

    @property
    def model(self) -> str:
        return self._model

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    def queue(self, *steps: ScriptedStep) -> None:
        """Append additional scripted responses or exceptions."""
        self._queue.extend(steps)

    def chat(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[ToolDefinition] = (),
        config: GenerationConfig | None = None,
    ) -> ChatResponse:
        self.calls.append(
            RecordedCall(
                messages=tuple(messages),
                tool_names=tuple(t.name for t in tools),
                config=config,
            )
        )
        if not self._queue:
            return self._default_response
        step = self._queue.pop(0)
        if isinstance(step, Exception):
            raise step
        if callable(step):
            return step(messages)
        return step
