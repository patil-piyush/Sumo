# 11. Security and Privacy

## Secrets
- Spotify tokens and provider API keys stored in the OS credential store, or an encrypted/git-ignored local file as a fallback
- `.env.example` documents variables; real `.env` is git-ignored
- Logs redact tokens and keys
- Pre-commit secret scanning recommended

## Local server
- Bind to loopback only
- Restrict CORS to the app's own origin
- Local session token between UI and backend so other local programs cannot casually call the API (recommended)

## Microphone
- Visible mic indicator whenever listening
- Wake word runs locally; audio not stored; no cloud STT in v1
- A mute switch disables the mic pipeline entirely

## Data
- Memory in a local SQLite file; user can export and delete
- No telemetry by default; if ever added, opt-in only

## Cloud providers
- When a cloud model is selected, prompts (including taste summaries and track names) are sent to that provider; show this clearly in settings
- Local model keeps everything on-device

## Spotify policy notes (**VERIFY** against current developer terms)
- Use Spotify data only as permitted; do not use Spotify content to train ML models; inference-time use is the design intent
- Follow attribution and branding guidelines
- Each user uses their own developer app (BYO client ID) which also keeps the project within Development Mode limits

## Open-source hygiene
- Choose a license (ADR-014 pending)
- Include a security policy file and a clear statement of what data leaves the machine
- Dependency pinning and periodic updates
