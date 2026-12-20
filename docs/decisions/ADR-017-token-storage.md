# ADR-017: Token storage (`keyring` / OS credential store)

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- `docs/04-spotify-integration.md` and `docs/11-security-and-privacy.md` require storing Spotify OAuth tokens outside the repo, preferring the OS credential store.
- The primary v1 platform is Windows 10/11.

## Decision
- Use **`keyring`** (MIT license) backed by the OS credential store (Windows Credential Manager on Windows), under service name `sumo-spotify`.
- Never silently write plaintext tokens inside the repository or working directory.

## Alternatives considered
- **`keyring` (OS credential store):** Encrypted by the OS per-user vault; standard cross-platform API (Windows Credential Manager, macOS Keychain, Linux Secret Service).
- **Encrypted local file:** Adds custom key-management complexity and passphrase UX burden.
- **Plaintext `.env` or JSON file:** Rejected — high accidental leak risk.

## Reasons
- Zero extra secrets or master passwords for the user.
- Keeps tokens completely out of the repo and out of git history.
- Reusable in Phase 6 for cloud LLM API keys.

## Consequences and trade-offs
- Headless Linux environments without a secret service daemon may need an explicit opt-in backend later (documented as a future concern).
- Windows Credential Manager has per-entry size limits (~2560 bytes UTF-16); Spotify token payloads fit comfortably, and unit tests verify payload size stays minimal.

## Revisit when
- Adding headless Raspberry Pi support (v2) where a keyring daemon may not be running by default.
