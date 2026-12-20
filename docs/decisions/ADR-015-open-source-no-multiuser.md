# ADR-015: Open source, no multi-user accounts

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The tool is personal first and will be published for others to run themselves.

## Decision
- No multi-user account system. Each install serves one person. Collaborative playlists are supported because Spotify manages them.

## Alternatives considered
- Hosted multi-user service
- Local single-user app

## Reasons
- Avoids hosting, auth and Spotify quota complications
- Keeps data local and privacy simple

## Consequences and trade-offs
- Sharing means sharing the project code, not a running service

## Revisit when
- There is demand for a hosted version and Spotify's access rules allow it
