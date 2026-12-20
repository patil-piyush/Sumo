# Engineering Standards

## Python
- Type hints everywhere in src; static type checking in CI
- Formatter and linter enforced (for example Ruff); tests with pytest
- Small modules; no module reaches across the dependency direction in repo-structure.md
- Typed models for tool inputs/outputs and API payloads
- No broad exception swallowing; map to the error taxonomy

## Frontend
- TypeScript preferred (owner is learning it; allow gradual adoption)
- Component tests for state-heavy parts
- No business logic in the UI

## Git workflow
- main always works; feature branches per phase item
- Conventional, descriptive commit messages
- Pull-request checklist: tests, docs updated, decision log updated if a decision changed

## Documentation
- Every module README states responsibility and interface
- Any new decision gets an ADR
- Items needing re-check are tagged VERIFY with a date when checked

## Logging
- Structured logs, redaction of secrets, debug level off by default
- Per-stage timing logs for voice and agent turns

## Dependencies
- Pin versions; review licenses before adding (especially wake word and TTS engines)
