# ADR-009: PKCE and bring-your-own Spotify client ID

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- The project will be open source; anyone should run it with their own Spotify API credentials.
- Spotify Development Mode limits apps to five users and requires the owner to have Premium.

## Decision
- Use OAuth PKCE (no client secret). Each user creates their own Spotify developer app and supplies its client ID.

## Alternatives considered
- Shared app with extended quota
- Client secret flow
- PKCE with per-user app

## Reasons
- No secret to leak in a public repo
- Matches the owner's open-source plan
- Avoids the quota process for a shared app

## Consequences and trade-offs
- Setup is slightly longer for new users (README must be clear)
- Each user needs Premium

## Revisit when
- Spotify changes Development Mode or offers a better distribution path
