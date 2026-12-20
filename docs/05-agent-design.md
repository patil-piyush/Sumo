# 05. Agent Design

## Responsibilities
- Turn spoken/typed requests into tool calls
- Ask clarifying questions only when needed
- Apply policy rules (confirmation, disambiguation, safety)
- Produce short replies suited for speech
- Use memory (preferences, taste, recent history) to personalize

## Framework
- LangGraph-style graph: understand -> (clarify?) -> plan/tool-call -> execute -> verify -> respond
- Chosen partly as a learning goal (see ADR-011)
- Provider-agnostic: the graph calls the provider interface

## Tool set (summary; full spec in engineering/tool-interface-spec.md)
- search_music, play, playback_control, set_volume, queue_add, like_track
- list_playlists, playlist_add, playlist_remove, create_playlist
- get_taste_summary, get_now_playing
- remember_preference, recall (memory tools)

## Behavior rules
- **Clear request:** act immediately ("pause", "next song", "play Tum Hi Ho")
- **Ambiguity:** if search returns several plausible matches and the request is specific, play the best match; if the name is generic or conflicting (same title, different artists), ask one short question
- **Missing playlist size:** ask once, then proceed
- **Explicit playlist request:** create immediately
- **Agent-initiated idea:** propose and wait for approval, unless the auto-create setting is on
- **Destructive actions:** confirm removals unless the user was explicit about the exact track and playlist
- **No invented tracks:** every track must resolve via search before it is added
- **Shuffle:** may be enabled autonomously when playing a playlist if the user has allowed autonomous shuffle (setting); report it in the reply
- **Language:** replies in English for v1; understand song/artist names in Hindi/Marathi (romanized or script)
- **Errors:** state what failed in plain language, offer one next step
- **Brevity:** spoken replies one or two short sentences; text replies may add detail

## Confirmation policy table
| Situation | Action |
|---|---|
| User explicitly says "create a playlist..." | Create, then summarize |
| Agent suggests a playlist | Ask approval |
| Auto-create setting on and agent suggests | Create, then tell the user |
| Remove track, user named track and playlist | Do it, then confirm result |
| Remove track, vague | Ask which one |
| Many tracks to be removed | Always ask |

## Prompt composition (conceptual)
- System rules (behavior above)
- Tool schemas
- Short memory context: preferences, recent commands, taste summary
- Current playback state
- User utterance

## Guardrails
- Tool arguments validated before execution
- Max tool calls per turn to avoid loops
- Timeouts per tool and per turn
- Refuse and explain when asked for unsupported actions (other apps, podcasts in v1)

## Evaluation
- Golden command suite with expected tool calls (docs/12)
- Metrics: correct tool, correct arguments, unnecessary questions, hallucinated tracks, turn latency
