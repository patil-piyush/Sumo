# 05. Agent Design

## Responsibilities
- Turn spoken/typed requests into tool calls
- Ask clarifying questions only when needed
- Apply policy rules (confirmation, disambiguation, safety)
- Produce short replies suited for speech (1-2 sentences)
- Use memory (preferences, taste, recent history) to personalize (Phase 3)

## Framework (ADR-011, ADR-019)
- Implemented with `langgraph==1.3.5` `StateGraph` inside `src/agent/graph.py`:
  `understand -> decide -> execute -> verify -> reply`
- Wrapped behind a provider-neutral `MusicAgent` interface returning `AgentTurnResult`.
- Guardrails:
  - `max_steps=6` default per turn
  - Duplicate/repeat tool-call loop detection (same name + normalized arguments)
  - Malformed tool call: retry once with corrective prompt, then return a polite failure

## Tool set (Phase 2, thin wrappers over locked `SpotifyClient`)
- `search_music`, `play`, `playback_control` (`pause`, `resume`, `next`, `previous`, `shuffle_on`, `shuffle_off`)
- `set_volume` (`absolute` / `relative`), `queue_add`, `queue_read`
- `like_track`, `unlike_track` (default to currently playing track)
- `list_playlists`, `read_playlist` (handles `track`, `episode`, `local`, `unknown`)
- `playlist_add`, `playlist_remove`, `transfer_playback`, `get_now_playing`
- *(Memory and playlist-creation tools arrive in Phase 3.)*

## Behavior rules
- **Clear request:** act immediately ("pause", "next song", "play Tum Hi Ho")
- **Truthfulness:** never claim an action succeeded unless the tool result confirms `ok=true`
- **No invented URIs:** always call `search_music` before playing, queuing, or liking a track by name
- **Idempotent pause / resume:** when `changed=false`, treat as success and state plainly that playback was already paused or playing
- **Restriction violated:** `error_code="restriction_violated"` is a playback-state restriction (e.g., no previous track), **never** reported as a permission error
- **Ambiguity:** specific requests ("play X by Y") with one clear match act immediately; generic titles with multiple distinct matches ask one short clarifying question
- **Unknown songs:** report zero matches honestly; never claim playback started
- **Missing playlist size:** ask once, then proceed (Phase 3)
- **Explicit playlist request:** create immediately (Phase 3)
- **Agent-initiated idea:** propose and wait for approval, unless the auto-create setting is on (ADR-010)
- **Destructive actions:** confirm vague or bulk removals; explicit single track + playlist removal acts directly
- **Language:** replies in English for v1; understand song/artist names in Hindi/Marathi (romanized or script)
- **Errors:** state what failed in plain language (`no_active_device`, `premium_required`, `rate_limited`, `quota_exceeded`, etc.), offer one next step
- **Scope:** politely refuse non-music requests in one short sentence
- **Brevity:** spoken-ready replies in 1-2 short sentences; no markdown tables/code blocks

## Confirmation policy table
| Situation | Action |
|---|---|
| User explicitly says "create a playlist..." | Create (once size known), then summarize (Phase 3) |
| Agent suggests a playlist | Ask approval |
| Auto-create setting on and agent suggests | Create, then tell the user |
| Remove track, user named track and playlist | Do it, then confirm result |
| Remove track, vague | Ask which one |
| Many tracks to be removed | Always ask |

## Evaluation
- 36-case golden command suite in `tests/golden_commands/cases.json` run via `scripts/run_golden.py` (docs/12)
- Acceptance target: **>= 85%** pass rate on the chosen local Ollama model
