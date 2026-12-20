"""Ollama local HTTP adapter implementing LLMProvider (ADR-008, ADR-016)."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Sequence
from typing import Any

import httpx

from src.providers.errors import (
    MalformedToolCallError,
    ModelNotFoundError,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from src.providers.models import (
    ChatResponse,
    GenerationConfig,
    Message,
    ProviderCapabilities,
    ToolCall,
    ToolDefinition,
)

DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_thinking_tags(text: str) -> str:
    """Remove <think>...</think> reasoning blocks leaked into content by hybrid models."""
    lower = text.lower()
    if "<think>" not in lower and "</think>" not in lower:
        return text.strip()
    cleaned = _THINK_BLOCK_RE.sub("", text).strip()
    lower = cleaned.lower()
    # Ollama's Qwen3 template may inject `<think>\n` in the prompt, so content can start mid-thought
    # and only contain a closing `</think>` tag.
    if "</think>" in lower:
        cleaned = cleaned[lower.index("</think>") + len("</think>") :].strip()
        lower = cleaned.lower()
    if "<think>" in lower:
        cleaned = cleaned[: lower.index("<think>")].strip()
    return cleaned


def _serialize_message(message: Message) -> dict[str, Any]:
    payload: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.role == "assistant" and message.tool_calls:
        payload["tool_calls"] = [
            {
                "type": "function",
                "function": {
                    "name": tc.name,
                    "arguments": tc.arguments,
                },
            }
            for tc in message.tool_calls
        ]
    if message.role == "tool" and message.tool_name:
        payload["tool_name"] = message.tool_name
    return payload


def _serialize_tool(tool: ToolDefinition) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def _parse_tool_calls(raw_calls: object, *, model: str) -> tuple[ToolCall, ...]:
    if raw_calls is None:
        return ()
    if not isinstance(raw_calls, list):
        raise MalformedToolCallError(
            "Model returned a non-list tool_calls field.",
            raw_payload=str(raw_calls),
            provider="ollama",
            model=model,
        )

    parsed: list[ToolCall] = []
    for idx, entry in enumerate(raw_calls):
        if not isinstance(entry, dict):
            raise MalformedToolCallError(
                f"Tool call entry #{idx} is not an object.",
                raw_payload=str(entry),
                provider="ollama",
                model=model,
            )
        fn = entry.get("function")
        if not isinstance(fn, dict):
            raise MalformedToolCallError(
                f"Tool call entry #{idx} is missing a 'function' object.",
                raw_payload=json.dumps(entry),
                provider="ollama",
                model=model,
            )
        fn_name = fn.get("name")
        if not isinstance(fn_name, str) or not fn_name.strip():
            raise MalformedToolCallError(
                f"Tool call entry #{idx} is missing a valid function name.",
                raw_payload=json.dumps(entry),
                provider="ollama",
                model=model,
            )
        raw_args = fn.get("arguments", {})
        if isinstance(raw_args, str):
            try:
                decoded = json.loads(raw_args)
            except json.JSONDecodeError as exc:
                raise MalformedToolCallError(
                    f"Tool call '{fn_name}' returned invalid JSON arguments.",
                    raw_payload=raw_args,
                    provider="ollama",
                    model=model,
                ) from exc
            if not isinstance(decoded, dict):
                raise MalformedToolCallError(
                    f"Tool call '{fn_name}' arguments must decode to a JSON object.",
                    raw_payload=raw_args,
                    provider="ollama",
                    model=model,
                )
            args = decoded
        elif isinstance(raw_args, dict):
            args = raw_args
        else:
            raise MalformedToolCallError(
                f"Tool call '{fn_name}' arguments must be an object or JSON string.",
                raw_payload=str(raw_args),
                provider="ollama",
                model=model,
            )

        call_id = entry.get("id")
        parsed.append(
            ToolCall(
                id=str(call_id) if call_id else f"call_{idx}",
                name=fn_name.strip(),
                arguments=args,
            )
        )
    return tuple(parsed)


class OllamaProvider:
    """Local Ollama REST adapter using httpx (/api/tags, /api/chat)."""

    def __init__(
        self,
        *,
        model: str,
        host: str = DEFAULT_OLLAMA_HOST,
        num_ctx: int = 4096,
        timeout_seconds: float = 60.0,
        think: bool | None = None,
        keep_alive: str = "10m",
        http_client: httpx.Client | None = None,
    ) -> None:
        self._model = model.strip()
        if not self._model:
            raise ValueError("Ollama model name must not be empty.")
        self._host = host.rstrip("/")
        self._num_ctx = num_ctx
        self._timeout_seconds = timeout_seconds
        self._think = think
        self._keep_alive = keep_alive
        self._owns_client = http_client is None
        self._http = (
            http_client if http_client is not None else httpx.Client(timeout=timeout_seconds)
        )
        self._capabilities = ProviderCapabilities(
            supports_tool_calling=True,
            supports_streaming=False,
            supports_structured_output=False,
            max_context_tokens=num_ctx,
        )

    @property
    def name(self) -> str:
        return "ollama"

    @property
    def model(self) -> str:
        return self._model

    @property
    def host(self) -> str:
        return self._host

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    def close(self) -> None:
        """Close the internal HTTP client if owned by this adapter."""
        if self._owns_client:
            self._http.close()

    def health_check(self, *, timeout_seconds: float = 5.0) -> bool:
        """Return True if the Ollama server responds to /api/tags, False if unreachable."""
        try:
            response = self._http.get(f"{self._host}/api/tags", timeout=timeout_seconds)
        except httpx.RequestError:
            return False
        return response.status_code == 200

    def list_models(self, *, timeout_seconds: float = 10.0) -> list[str]:
        """Return model tags currently pulled in the local Ollama instance."""
        try:
            response = self._http.get(f"{self._host}/api/tags", timeout=timeout_seconds)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"Timed out connecting to Ollama at {self._host}.",
                provider="ollama",
                model=self._model,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(
                f"Ollama is not running or unreachable at {self._host}. "
                "Start Ollama with 'ollama serve' (or open the Ollama app) and retry.",
                provider="ollama",
                model=self._model,
            ) from exc

        if response.status_code >= 400:
            raise self._map_http_error(response)

        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "Ollama returned invalid JSON from /api/tags.",
                provider="ollama",
                model=self._model,
            ) from exc

        raw_models = data.get("models") if isinstance(data, dict) else None
        if not isinstance(raw_models, list):
            return []
        return [
            str(entry["name"])
            for entry in raw_models
            if isinstance(entry, dict) and entry.get("name")
        ]

    def chat(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[ToolDefinition] = (),
        config: GenerationConfig | None = None,
    ) -> ChatResponse:
        """Send a non-streaming /api/chat request to Ollama and normalize the response."""
        eff = config or GenerationConfig(
            num_ctx=self._num_ctx,
            timeout_seconds=self._timeout_seconds,
            think=self._think,
        )
        options: dict[str, Any] = {
            "temperature": eff.temperature,
            "num_ctx": eff.num_ctx,
        }
        if eff.max_tokens is not None:
            options["num_predict"] = eff.max_tokens

        body: dict[str, Any] = {
            "model": self._model,
            "messages": [_serialize_message(m) for m in messages],
            "stream": False,
            "keep_alive": self._keep_alive,
            "options": options,
        }
        if tools:
            body["tools"] = [_serialize_tool(t) for t in tools]
        think_flag = eff.think if eff.think is not None else self._think
        if think_flag is not None:
            body["think"] = think_flag

        started = time.perf_counter()
        try:
            response = self._http.post(
                f"{self._host}/api/chat",
                json=body,
                timeout=eff.timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"Ollama model '{self._model}' timed out after {eff.timeout_seconds:.0f}s.",
                provider="ollama",
                model=self._model,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(
                f"Ollama is not running or unreachable at {self._host}. "
                "Start Ollama and make sure the server is listening.",
                provider="ollama",
                model=self._model,
            ) from exc
        latency_ms = (time.perf_counter() - started) * 1000.0

        if response.status_code >= 400:
            raise self._map_http_error(response)

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(
                "Ollama returned non-JSON data from /api/chat.",
                provider="ollama",
                model=self._model,
            ) from exc

        msg = payload.get("message") if isinstance(payload, dict) else None
        if not isinstance(msg, dict):
            raise ProviderError(
                "Ollama /api/chat response did not include a 'message' object.",
                provider="ollama",
                model=self._model,
            )

        content = _strip_thinking_tags(str(msg.get("content") or ""))
        tool_calls = _parse_tool_calls(msg.get("tool_calls"), model=self._model)
        prompt_tokens = payload.get("prompt_eval_count")
        completion_tokens = payload.get("eval_count")

        return ChatResponse(
            content=content,
            tool_calls=tool_calls,
            model=str(payload.get("model") or self._model),
            latency_ms=latency_ms,
            prompt_tokens=int(prompt_tokens) if isinstance(prompt_tokens, int) else None,
            completion_tokens=(
                int(completion_tokens) if isinstance(completion_tokens, int) else None
            ),
        )

    def _map_http_error(self, response: httpx.Response) -> ProviderError:
        detail = ""
        try:
            data = response.json()
            if isinstance(data, dict) and data.get("error"):
                detail = str(data["error"])
        except ValueError:
            detail = response.text.strip()[:200]

        if response.status_code == 404 or "not found" in detail.lower():
            return ModelNotFoundError(
                f"Ollama model '{self._model}' is not available locally. "
                f"Pull it first with: ollama pull {self._model}",
                provider="ollama",
                model=self._model,
            )
        if response.status_code in {401, 403}:
            return ProviderAuthError(
                f"Ollama rejected the request ({response.status_code}): {detail or 'unauthorized'}",
                provider="ollama",
                model=self._model,
            )
        if response.status_code == 429:
            return ProviderRateLimitError(
                "Ollama rate-limited the request. Please retry shortly.",
                provider="ollama",
                model=self._model,
            )
        return ProviderError(
            f"Ollama returned HTTP {response.status_code}" + (f": {detail}" if detail else "."),
            provider="ollama",
            model=self._model,
        )
