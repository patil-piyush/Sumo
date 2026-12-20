# ADR-006: Tauri as the desktop shell (browser UI first)

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- The app is an always-on assistant with a thin UI; speech runs in Python so the shell's speech support is irrelevant.
- Choices: Electron or Tauri.

## Decision
- Build the UI as a normal web app against the local server first. Wrap it in Tauri in Phase 7 with the Python backend as a bundled sidecar.

## Alternatives considered
- Electron
- Tauri
- Plain browser tab only

## Reasons
- Lower memory and size than Electron, good for background use
- Thin shell makes the choice easy to reverse
- Building in the browser first avoids shell problems during core development

## Consequences and trade-offs
- Python sidecar packaging is fiddly
- Contributors need minimal Rust tooling
- System webview differences across OS versions

## Revisit when
- Packaging proves too painful; switch to Electron (UI is unchanged)
