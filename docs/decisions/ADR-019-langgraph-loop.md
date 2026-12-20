# ADR-019: LangGraph agent loop implementation

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- ADR-011 adopts a LangGraph-style graph (`understand -> decide -> execute -> verify -> reply`) behind a thin internal interface.
- The environment runs Windows with Python 3.14.10.

## Decision
- Use **`langgraph==1.3.5`** (MIT license) `StateGraph` inside `src/agent/graph.py`, wrapped behind a framework-independent `MusicAgent` class returning a typed `AgentTurnResult`.
- Keep all prompts, tool schemas, `Message` models, and `ToolResult` types outside LangGraph so swapping orchestration later affects only `src/agent/graph.py`.
- Verified Python 3.14 compatibility on 2026-12-20 (`pip install langgraph` resolved native wheels including `langgraph-checkpoint==4.4.1`, `pydantic-core==2.50.5`, `ormsgpack==1.13.1`).
- Guardrails enforced in the graph:
  - Maximum steps per turn (`max_steps=6` default).
  - Duplicate/repeat tool-call loop detection (same tool name + normalized arguments twice in one turn).
  - Malformed tool-call recovery: retry once with a corrective system/user hint, then return a polite failure message.

## Alternatives considered
- **Hand-written while loop:** Simpler, but skips the owner's explicit LangGraph learning goal (ADR-011).
- **LangGraph `create_react_agent` prebuilt:** Tightly couples tool execution to LangChain `BaseTool` and chat model classes, bypassing our `LLMProvider` contract.
- **Custom `StateGraph` with our nodes (chosen):** Clean learning artifact, full control over verification, loop guards, malformed-call retry, and future confirmation interrupts.

## Reasons
- Explicitly satisfies ADR-011 while preserving ADR-008's provider neutrality.
- Explicit graph nodes map naturally to Phase 3 memory injection and confirmation flows.

## Consequences and trade-offs
- Adds `langgraph` and `langchain-core` dependencies (pinned in `pyproject.toml`).
- `langgraph` dynamic state typing is wrapped carefully so `mypy --strict` stays clean.

## Revisit when
- A LangGraph upgrade breaks Python 3.14 compatibility or obstructs Phase 4/5 streaming latency.
