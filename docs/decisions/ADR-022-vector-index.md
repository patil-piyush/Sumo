# ADR-022: Vector index (`sqlite-vec` in single-file SQLite)

- **Date:** 2026-12-20
- **Status:** Accepted (delegated)

## Context
- ADR-007 selects SQLite as the single local memory database, paired with a lightweight local vector index (`sqlite-vec` or Chroma).
- Environment: Windows 11, Python 3.14.10.

## Decision
- Use **`sqlite-vec==0.1.9`** (MIT / Apache-2.0 dual-licensed) loaded directly into Python 3.14's built-in `sqlite3` (SQLite **3.50.4**, which supports `enable_load_extension(True)` natively on Windows).
- Store vectors in a `vec0` virtual table (`memory_vectors`) in the **same SQLite file** as structured tables (`settings`, `preferences`, `command_log`, `taste_snapshots`, `playlists_created`, `memory_notes`, `embeddings_meta`).
- Verified live on 2026-12-20:
  - `pip install sqlite-vec==0.1.9` installed `sqlite_vec-0.1.9-py3-none-win_amd64.whl` cleanly.
  - `select vec_version()` returned `('v0.1.9',)` in built-in Python 3.14 `sqlite3`.
  - `pysqlite3-binary` has no Python 3.14 Windows wheel and is **not needed**.

## Alternatives considered
- **`sqlite-vec` (chosen):** Zero extra server, single DB file, trivial backup/export/wipe, native Windows `win_amd64` wheel, works with built-in Python 3.14 `sqlite3`.
- **Chroma (`chromadb`):** Much heavier dependency tree and creates separate storage directories alongside SQLite.
- **Pure-Python cosine scan over BLOBs:** Zero C-extension dependency, but slower at larger scales and lacks `vec0` indexing syntax.
- **LanceDB / DuckDB:** Overkill for a personal music agent with hundreds to low thousands of notes.

## Reasons
- Keeps the entire Sumo memory state in one portable `.db` file (easy export, wipe, and future Raspberry Pi port).
- Smallest install footprint and fastest setup on Windows.

## Consequences and trade-offs
- Uses brute-force exact KNN inside `vec0`, which is sub-millisecond for thousands of notes and ideal for personal memory scale.
- Changing vector dimensions requires dropping and recreating `memory_vectors` from `memory_notes` (documented in ADR-021).

## Revisit when
- Personal memory grows beyond ~100k vectors or a target platform lacks a `sqlite-vec` binary wheel (e.g., Windows ARM64).
