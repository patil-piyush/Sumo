# ADR-005: Voice pipeline runs in Python, not the browser

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- The owner first accepted browser speech recognition for v1 and offline for v2.
- Desktop shells do not reliably support browser speech recognition, and a wake word must work while the window is hidden.

## Decision
- Wake word, VAD, STT and TTS run locally in the Python backend. Push-to-talk is built first.

## Alternatives considered
- Browser Web Speech API in the UI
- Cloud STT
- Local Python pipeline

## Reasons
- Browser speech support is inconsistent in Electron/Tauri webviews
- Local pipeline is already offline, which achieves the v2 goal early
- Same code runs on Raspberry Pi later
- Audio stays on the machine

## Consequences and trade-offs
- Needs CPU headroom and careful tuning for latency
- Hindi/Marathi quality needs larger models later
- Echo/ducking problem must be solved (docs/06)

## Revisit when
- Local STT latency or accuracy is unacceptable on the laptop
