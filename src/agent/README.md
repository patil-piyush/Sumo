# agent
- Responsibility: LangGraph agent loop (`understand -> decide -> execute -> verify -> reply`), behavior & confirmation policies, and thin typed tool wrappers over the locked `SpotifyClient`
- Public interface: `MusicAgent`, `AgentTurnResult`, `build_spotify_tools`, `ToolResult`, `ToolSpec`, `POLICY_SUMMARY`, `build_system_prompt`
- Must not: import `api` or `voice`; call Spotify HTTP directly (always go through `SpotifyClient`); invent URIs or claim unconfirmed actions succeeded
- See: `docs/05-agent-design.md`, `engineering/tool-interface-spec.md`, ADR-010, ADR-011, ADR-019
