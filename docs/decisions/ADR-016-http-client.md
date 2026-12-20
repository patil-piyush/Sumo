# ADR-016: HTTP client library (`httpx`)

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- Phase 1 needs a typed, testable HTTP client for Spotify Web API requests and OAuth PKCE token exchanges.
- Phase 4 introduces FastAPI, where async compatibility may be useful alongside sync calls.

## Decision
- Use **`httpx`** (BSD-3-Clause license) as the sole HTTP client in `src/spotify/`.

## Alternatives considered
- **`httpx`:** Modern API, native type hints, built-in `MockTransport` for offline unit tests, sync and async support, explicit timeouts.
- **`requests`:** Very mature, but sync-only and weaker typing/mocking story without extra plugins.
- **`urllib.request` (stdlib):** Zero dependencies, but verbose and error-prone for timeouts, headers, and testing.

## Reasons
- Built-in `httpx.MockTransport` enables clean unit tests with zero extra mocking servers.
- First-class type annotations align with `engineering/coding-standards.md`.
- Same library works cleanly with FastAPI in later phases.

## Consequences and trade-offs
- Adds a small dependency tree (`httpx`, `httpcore`, `anyio`, `certifi`, `h11`, `idna`).
- Versions are pinned in `pyproject.toml`.

## Revisit when
- If async migration or performance profiling reveals issues with `httpx`.
