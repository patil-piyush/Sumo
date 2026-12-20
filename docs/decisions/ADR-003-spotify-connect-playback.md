# ADR-003: Control playback via Spotify Connect, not an in-app player

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- Options: play music inside the app using the Web Playback SDK, or control an existing Spotify device through the Web API.
- The owner asked which is more feasible and better for future use and open-source distribution.

## Decision
- v1 controls the Spotify desktop app (or any active device) through the Web API. The Web Playback SDK is a possible v2 option.

## Alternatives considered
- Web Playback SDK in the app's UI
- Hybrid from day one
- Spotify Connect control only

## Reasons
- Works on any device, including a future Pi or phone
- Avoids DRM issues in desktop webviews (for example Electron does not bundle Widevine)
- A user reported the SDK player connection hanging in Development Mode after the 2026 changes (single report, VERIFY)
- Simpler to implement and test

## Consequences and trade-offs
- Requires Spotify running on some device and an active device for playback
- No custom playback visualizations tied to the audio stream

## Revisit when
- The SDK works reliably in Development Mode, or users ask for a self-contained player
