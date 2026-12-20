# ADR-013: English voice first, multilingual later

- **Date:** 2026-12-20
- **Status:** Accepted (owner)

## Context
- The owner listens to English, Hindi and Marathi music; voice recognition quality differs by language.

## Decision
- v1 voice commands default to English. Song and artist names in Hindi/Marathi are handled through search. Hindi/Marathi spoken commands are a v2 goal.

## Alternatives considered
- Multilingual voice from the start
- English first

## Reasons
- Reduces STT size and latency on the laptop
- Gets the full pipeline working before tuning languages

## Consequences and trade-offs
- Spoken Hindi/Marathi commands not supported in v1
- Romanized song names may be misheard by an English model

## Revisit when
- Phase 5 is stable and larger speech models fit the hardware
