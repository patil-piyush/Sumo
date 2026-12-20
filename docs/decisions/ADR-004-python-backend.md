# ADR-004: Python for agent and backend

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The owner's strengths include JavaScript/Node and Python; the project has ML, voice and agent components.
- Agent frameworks, speech models and local model tooling are strongest in Python.

## Decision
- Agent logic, voice pipeline, memory and server are written in Python; the UI is React.

## Alternatives considered
- Node/Express backend (owner's full-stack stack)
- Python backend

## Reasons
- Best ecosystem for LangGraph, faster-whisper, wake word engines, embeddings
- Reusable on Raspberry Pi
- Fits the owner's learning goals

## Consequences and trade-offs
- Packaging a Python backend for desktop distribution needs extra work (sidecar)
- Two languages in the repo (Python and TypeScript/JavaScript)

## Revisit when
- Packaging cost becomes prohibitive
