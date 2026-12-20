"""LangGraph-backed agent loop (ADR-011, ADR-019): understand->decide->execute->verify->reply."""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from src.agent.fast_path import match_fast_path
from src.agent.policy import MALFORMED_TOOL_RETRY_PROMPT, build_system_prompt
from src.agent.tools import ToolResult, ToolSpec
from src.memory import MemoryRetriever, MemoryService
from src.providers import (
    GenerationConfig,
    LLMProvider,
    MalformedToolCallError,
    Message,
    ProviderError,
    ToolCall,
)


class ExecutedToolCall(BaseModel):
    """Record of a single tool invocation and structured outcome during a turn."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result: ToolResult


class AgentTurnResult(BaseModel):
    """Framework-independent result returned for a single user utterance."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    reply: str
    tool_calls: tuple[ExecutedToolCall, ...] = ()
    steps: int = 0
    latency_ms: float = 0.0
    provider: str = ""
    model: str = ""
    error_code: str | None = None
    halted_reason: str | None = None
    fast_path: bool = False


class _AgentState(TypedDict):
    messages: list[Message]
    pending_tool_calls: list[ToolCall]
    executed_tools: list[ExecutedToolCall]
    seen_signatures: list[str]
    steps: int
    max_steps: int
    malformed_retries: int
    reply: str
    error_code: str | None
    halted_reason: str | None
    memory_context: str
    playback_context: str
    done: bool


def _call_signature(call: ToolCall) -> str:
    return f"{call.name}:{json.dumps(call.arguments, sort_keys=True, default=str)}"


class MusicAgent:
    """Thin framework-independent wrapper around the LangGraph agent loop."""

    def __init__(
        self,
        provider: LLMProvider,
        tools: dict[str, ToolSpec],
        *,
        max_steps: int = 6,
        generation_config: GenerationConfig | None = None,
        enable_fast_path: bool = True,
        memory: MemoryService | None = None,
        retriever: MemoryRetriever | None = None,
    ) -> None:
        self._provider = provider
        self._tools = dict(tools)
        self._tool_defs = tuple(spec.definition for spec in self._tools.values())
        self._max_steps = max(1, max_steps)
        self._generation_config = generation_config
        self._enable_fast_path = enable_fast_path
        self._memory = memory
        self._retriever = retriever
        self._graph: Any = self._compile_graph()

    @property
    def provider(self) -> LLMProvider:
        return self._provider

    @property
    def tools(self) -> dict[str, ToolSpec]:
        return dict(self._tools)

    def _compile_graph(self) -> Any:
        graph: StateGraph[_AgentState] = StateGraph(_AgentState)
        graph.add_node("understand", self._node_understand)
        graph.add_node("decide", self._node_decide)
        graph.add_node("execute", self._node_execute)
        graph.add_node("verify", self._node_verify)
        graph.add_node("reply", self._node_reply)

        graph.add_edge(START, "understand")
        graph.add_edge("understand", "decide")
        graph.add_conditional_edges(
            "decide",
            self._route_after_decide,
            {
                "execute": "execute",
                "retry": "decide",
                "reply": "reply",
            },
        )
        graph.add_edge("execute", "verify")
        graph.add_conditional_edges(
            "verify",
            self._route_after_verify,
            {
                "decide": "decide",
                "reply": "reply",
            },
        )
        graph.add_edge("reply", END)
        return graph.compile()

    def _node_understand(self, state: _AgentState) -> dict[str, Any]:
        """Prepare the turn with system rules, optional memory, and playback context."""
        system_text = build_system_prompt(
            memory_context=state["memory_context"],
            playback_context=state["playback_context"],
        )
        messages = list(state["messages"])
        if not messages or messages[0].role != "system":
            messages.insert(0, Message(role="system", content=system_text))
        else:
            messages[0] = Message(role="system", content=system_text)
        return {"messages": messages}

    def _node_decide(self, state: _AgentState) -> dict[str, Any]:
        """Ask the active LLM provider for assistant text or tool call(s)."""
        if state["steps"] >= state["max_steps"]:
            return {
                "done": True,
                "halted_reason": "max_steps",
                "pending_tool_calls": [],
                "reply": state["reply"]
                or "I stopped before finishing because that took too many steps. Please try again.",
            }

        try:
            response = self._provider.chat(
                state["messages"],
                tools=self._tool_defs,
                config=self._generation_config,
            )
        except MalformedToolCallError:
            if state["malformed_retries"] < 1:
                messages = list(state["messages"])
                messages.append(Message(role="user", content=MALFORMED_TOOL_RETRY_PROMPT))
                return {
                    "messages": messages,
                    "malformed_retries": state["malformed_retries"] + 1,
                    "steps": state["steps"] + 1,
                    "pending_tool_calls": [],
                }
            return {
                "done": True,
                "error_code": "malformed_tool_call",
                "halted_reason": "malformed_tool_call",
                "pending_tool_calls": [],
                "steps": state["steps"] + 1,
                "reply": (
                    "Sorry, I couldn't format that Spotify action properly. "
                    "Please rephrase your request."
                ),
            }
        except ProviderError as exc:
            return {
                "done": True,
                "error_code": exc.code,
                "halted_reason": "provider_error",
                "pending_tool_calls": [],
                "steps": state["steps"] + 1,
                "reply": exc.message,
            }

        messages = list(state["messages"])
        messages.append(
            Message(
                role="assistant",
                content=response.content,
                tool_calls=response.tool_calls,
            )
        )
        if not response.tool_calls:
            return {
                "messages": messages,
                "pending_tool_calls": [],
                "steps": state["steps"] + 1,
                "reply": response.content.strip() or "Done.",
                "done": True,
            }

        return {
            "messages": messages,
            "pending_tool_calls": list(response.tool_calls),
            "steps": state["steps"] + 1,
            "done": False,
        }

    def _route_after_decide(self, state: _AgentState) -> Literal["execute", "retry", "reply"]:
        if state["done"]:
            return "reply"
        if state["pending_tool_calls"]:
            return "execute"
        return "retry"

    def _node_execute(self, state: _AgentState) -> dict[str, Any]:
        """Validate and execute pending tool calls with duplicate-loop detection."""
        messages = list(state["messages"])
        executed = list(state["executed_tools"])
        seen = list(state["seen_signatures"])
        halted_reason: str | None = state["halted_reason"]
        done = False
        reply = state["reply"]

        for call in state["pending_tool_calls"]:
            sig = _call_signature(call)
            if sig in seen:
                halted_reason = "loop_detected"
                done = True
                reply = (
                    "I stopped because I was repeating the same Spotify action. "
                    "Please try rephrasing your request."
                )
                break
            seen.append(sig)

            spec = self._tools.get(call.name)
            if spec is None:
                result = ToolResult(
                    ok=False,
                    tool_name=call.name,
                    error_code="unknown_tool",
                    message=f"Unknown tool '{call.name}'. Use only the provided tools.",
                )
            else:
                result = spec.handler(call.arguments)

            executed.append(
                ExecutedToolCall(name=call.name, arguments=call.arguments, result=result)
            )
            messages.append(
                Message(
                    role="tool",
                    tool_call_id=call.id,
                    tool_name=call.name,
                    content=json.dumps(
                        result.model_dump(mode="json"), ensure_ascii=False, default=str
                    ),
                )
            )

        return {
            "messages": messages,
            "pending_tool_calls": [],
            "executed_tools": executed,
            "seen_signatures": seen,
            "halted_reason": halted_reason,
            "done": done,
            "reply": reply,
        }

    def _node_verify(self, state: _AgentState) -> dict[str, Any]:
        """Enforce step limit before cycling back to the model to summarize or continue."""
        if state["done"]:
            return {}
        if state["steps"] >= state["max_steps"]:
            last_msg = (
                state["executed_tools"][-1].result.message
                if state["executed_tools"]
                else "I reached the maximum number of steps for this request."
            )
            return {
                "done": True,
                "halted_reason": "max_steps",
                "reply": last_msg,
            }
        return {}

    def _route_after_verify(self, state: _AgentState) -> Literal["decide", "reply"]:
        return "reply" if state["done"] else "decide"

    def _node_reply(self, state: _AgentState) -> dict[str, Any]:
        """Finalize the reply string for the turn."""
        reply = state["reply"].strip()
        if not reply:
            if state["executed_tools"]:
                reply = state["executed_tools"][-1].result.message
            else:
                reply = "Sorry, I couldn't complete that request."
        return {"reply": reply}

    def _log_turn(self, user_text: str, turn: AgentTurnResult) -> None:
        if self._memory is None:
            return
        try:
            self._memory.log_command(
                utterance=user_text,
                provider=turn.provider,
                model=turn.model,
                tool_calls=[
                    {"name": tc.name, "arguments": tc.arguments, "ok": tc.result.ok}
                    for tc in turn.tool_calls
                ],
                outcome="failure" if turn.error_code else "success",
                error_code=turn.error_code,
                latency_ms=turn.latency_ms,
            )
        except ValueError:
            # Never crash a turn if the utterance contained secret-like text rejected by memory.
            return

    def run_turn(
        self,
        user_text: str,
        *,
        history: Sequence[Message] = (),
        memory_context: str = "",
        playback_context: str = "",
    ) -> AgentTurnResult:
        """Process a single user utterance and return a structured, truthful turn result."""
        started = time.perf_counter()

        if self._enable_fast_path:
            intent = match_fast_path(user_text)
            if intent is not None and intent.tool_name in self._tools:
                spec = self._tools[intent.tool_name]
                result = spec.handler(intent.arguments)
                latency_ms = (time.perf_counter() - started) * 1000.0
                fp_turn = AgentTurnResult(
                    reply=result.message,
                    tool_calls=(
                        ExecutedToolCall(
                            name=intent.tool_name,
                            arguments=intent.arguments,
                            result=result,
                        ),
                    ),
                    steps=1,
                    latency_ms=latency_ms,
                    provider="fast_path",
                    model="deterministic",
                    error_code=result.error_code,
                    fast_path=True,
                )
                self._log_turn(user_text, fp_turn)
                return fp_turn

        effective_memory = memory_context
        if not effective_memory and self._retriever is not None:
            effective_memory = self._retriever.build_context(user_text)

        messages = [m for m in history if m.role != "system"]
        messages.append(Message(role="user", content=user_text))

        initial_state: _AgentState = {
            "messages": messages,
            "pending_tool_calls": [],
            "executed_tools": [],
            "seen_signatures": [],
            "steps": 0,
            "max_steps": self._max_steps,
            "malformed_retries": 0,
            "reply": "",
            "error_code": None,
            "halted_reason": None,
            "memory_context": effective_memory,
            "playback_context": playback_context,
            "done": False,
        }

        final_state: _AgentState = self._graph.invoke(initial_state)
        latency_ms = (time.perf_counter() - started) * 1000.0

        turn = AgentTurnResult(
            reply=final_state["reply"],
            tool_calls=tuple(final_state["executed_tools"]),
            steps=final_state["steps"],
            latency_ms=latency_ms,
            provider=self._provider.name,
            model=self._provider.model,
            error_code=final_state["error_code"],
            halted_reason=final_state["halted_reason"],
            fast_path=False,
        )
        self._log_turn(user_text, turn)
        return turn
