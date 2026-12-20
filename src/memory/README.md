# memory
- Responsibility: SQLite access, migrations, settings, command log, taste profile, embeddings, retrieval
- Interface: read/write services with typed models; export and delete
- Must not: store provider-specific formats; call LLM providers except the fixed embedding model
- See: docs/07-memory-design.md, engineering/data-model.md
