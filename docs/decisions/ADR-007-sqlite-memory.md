# ADR-007: SQLite plus a vector index for memory; no Neo4j or MongoDB

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- The owner asked whether to use a graph database such as Neo4j or MongoDB.
- Memory needs: preferences, command history, taste profile, semantic recall; open-source distribution; model-independent.

## Decision
- Use SQLite (single file) with a local vector index (sqlite-vec or Chroma). Revisit a graph model only if multi-hop queries become necessary.

## Alternatives considered
- Neo4j
- MongoDB
- SQLite plus vectors

## Reasons
- Neo4j: separate server, heavy install, relationships here are small and shallow, so it adds cost without features
- MongoDB: every user must run a server; data is mostly structured
- SQLite: zero setup, portable to Pi, works with LangGraph checkpointing

## Consequences and trade-offs
- Relationship-style queries are written as SQL joins
- Vector search capability depends on the chosen extension

## Revisit when
- Queries need deep relationship traversal across artists, genres and listening patterns that SQL handles poorly
