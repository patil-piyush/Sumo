# ADR-001: Spotify only

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The original idea was one agent for all music apps (YouTube Music, Spotify, others).
- Research showed only Spotify and Apple Music have official APIs; YouTube Music has only unofficial libraries; Indian services (JioSaavn, Gaana, Wynk) have no official APIs.

## Decision
- Build for Spotify only in v1.

## Alternatives considered
- Multi-app support from the start
- Spotify plus YouTube Music via an unofficial library
- Spotify only

## Reasons
- Official, documented API with playlist and playback control
- Unofficial APIs can break or violate terms
- A smaller scope lets the agent, voice and memory be done properly
- Owner decided to add other apps only if specific official APIs appear

## Consequences and trade-offs
- Users of other services are not supported
- The Spotify module is isolated behind an interface so a second service can be added later

## Revisit when
- An official API for another service appears, or Spotify access rules make the project unviable
