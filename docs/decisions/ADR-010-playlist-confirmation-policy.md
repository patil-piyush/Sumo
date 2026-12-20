# ADR-010: Playlist confirmation policy

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The agent can create playlists on request or on its own suggestion.

## Decision
- If the user explicitly asks to create a playlist, create it immediately. If the agent suggests one, ask for approval. A setting lets the user allow the agent to create playlists without asking (default off). The agent asks for playlist size when the user does not give one.

## Alternatives considered
- Always ask
- Never ask
- Ask only when agent-initiated

## Reasons
- Matches user intent: explicit commands should not trigger extra friction
- Autonomy stays opt-in

## Consequences and trade-offs
- Needs an approval UI and voice approval phrases
- Must reliably distinguish explicit requests from suggestions

## Revisit when
- Users report too many or too few confirmations
