# 12. Testing and Evaluation

## Test layers
- **Unit:** pure logic (parsing, policies, taste summarization, memory read/write)
- **Contract:** Spotify module against recorded fixtures and a mock server; provider adapters against recorded responses
- **Golden commands:** utterance -> expected tool call(s) and arguments; runs against the real agent with each provider
- **Integration:** real Spotify account on a test run (manual or opt-in), real Ollama
- **Voice:** recorded audio samples; wake/false-trigger tests
- **UI:** component tests and a short manual checklist per release

## Golden command suite
- 30-40 commands in Phase 2, growing over time
- Categories: play (song/artist/album/playlist), transport, volume, shuffle, queue, like, playlist add/remove, playlist creation (mood/taste, with and without size), ambiguous names, Hindi/Marathi titles, noisy phrasing, unsupported requests, error cases
- Each case lists: input, expected tool(s), expected arguments (or acceptable set), whether a clarifying question is expected
- Stored in tests/golden_commands as data files

## Metrics
- Correct tool rate
- Correct arguments rate
- Unneeded-question rate
- Hallucinated-track rate (target zero after resolution step)
- Playlist valid-track rate (target at least 80%)
- Turn latency (p50/p95)
- Provider comparison table kept in the repo

## Playlist quality checks
- Duplicates, wrong language, wrong artist
- Matches requested size
- Includes new songs only when enabled
- Reviewed manually on a sample of prompts per phase

## CI
- Lint, type check, unit and contract tests on every push
- Golden suite on demand (needs a model), results published as artifacts

## Definition of done per phase
- Acceptance criteria in docs/13 met
- Tests added for new behavior
- Docs and decisions log updated
