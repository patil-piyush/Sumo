# ADR-012: New-songs discovery default and toggle

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- Generated playlists can include only familiar music or also new songs.

## Decision
- Include new songs by default; provide a settings toggle to turn it off.

## Alternatives considered
- Taste-only playlists
- Always mix in new songs
- Default on with a toggle

## Reasons
- Discovery is a major reason to use an agent
- A toggle respects users who want familiar music only

## Consequences and trade-offs
- Quality checks must detect when the toggle is ignored
- Discovery depends on LLM knowledge plus Spotify search (recommendation endpoints are restricted)

## Revisit when
- Users find discovery results poor
