# ADR-014: License choice

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The project will be open source on GitHub.
- A permissive license was desired to maximize adoption and suit a portfolio project.

## Decision
- Use the **MIT License** (chosen by the project owner in Phase 0).

## Comparison of candidates
| Criterion | MIT | Apache-2.0 |
|---|---|---|
| Simplicity & length | Very short, widely understood | Longer, more formal clauses |
| Permissive (commercial & personal use) | Yes | Yes |
| Explicit patent grant & retaliation clause | No | Yes |
| Obligation to state changes in modified files | No | Yes |
| Compatibility with GPLv2 | Yes | No (GPLv3 only) |
| Ecosystem fit (Python / OSS voice projects) | Very common | Common for larger org-backed projects |

## Alternatives considered
- **MIT:** Selected — minimal friction, familiar, permissive.
- **Apache-2.0:** Strong alternative with explicit patent grant; heavier boilerplate than needed for a personal open-source starter project.
- **GPL-family:** Rejected — copyleft requirements reduce reuse and adoption flexibility.

## Reasons
- Maximizes ease of contribution and reuse.
- Matches the owner's explicit choice for Phase 0.

## Consequences and trade-offs
- No explicit patent license clause (acceptable for this project's scope).
- Dependency licenses must still be reviewed individually before adding (especially wake word and TTS engines in Phase 5).

## Revisit when
- If the project introduces patent-sensitive contributions or transitions to multi-organization stewardship.
