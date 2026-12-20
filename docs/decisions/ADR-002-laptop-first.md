# ADR-002: Laptop first, Raspberry Pi and phone later

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The agent should eventually be Alexa-like on multiple devices.
- Phones restrict background listening; a Pi needs a stable, light backend.

## Decision
- Build and ship on a Windows laptop first. Raspberry Pi and phone are future (maybe) targets.

## Alternatives considered
- Phone first
- Raspberry Pi first
- Laptop first

## Reasons
- Fastest development and debugging loop
- Always-listening is practical on a laptop and Pi, hard on iOS/Android
- A Python backend with a clean API can later serve other clients

## Consequences and trade-offs
- v1 tuned to laptop hardware (6 GB VRAM)
- Voice and model choices must keep a path to lighter hardware

## Revisit when
- The laptop version is stable and the owner wants to start the Pi/phone work
