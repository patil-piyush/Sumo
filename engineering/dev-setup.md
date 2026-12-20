# Developer Setup (Windows PowerShell)

## Prerequisites
- Windows 10/11, Git
- Python **3.14.10** (pinned in `.python-version`)
- Spotify Premium account (required by Spotify Development Mode)
- Later phases: Node.js (UI), Ollama (Phase 2), Rust toolchain (Tauri, Phase 7), microphone & speakers (Phase 5)

## Local environment setup
From a fresh clone in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
pre-commit install
Copy-Item .env.example .env
```

Open `.env` (git-ignored) and fill in your `SPOTIFY_CLIENT_ID`. Keep `SPOTIFY_REDIRECT_URI=http://127.0.0.1:8765/callback` (Spotify forbids `localhost`).

Verify setup:
```powershell
python scripts/hello.py
pytest
ruff check .
mypy src scripts tests
python scripts/check_secrets.py --history
```

## Spotify app setup (click-by-click)
1. Go to https://developer.spotify.com/dashboard and log in with your **Spotify Premium** account.
2. Click **Create app**.
3. Fill in:
   - **App name:** e.g. `Sumo Local`
   - **App description:** e.g. `Personal local voice-controlled Spotify agent`
   - **Redirect URIs:** `http://127.0.0.1:8765/callback` (click **Add**; do **not** use `localhost`)
   - **Which API/SDKs are you planning to use?** Check **Web API**.
4. Accept the Developer Terms and click **Save**.
5. On the app overview page, click **Settings** and copy the **Client ID**. (Do **not** copy or use the Client Secret — Sumo uses OAuth PKCE.)
6. Paste the Client ID into your local `.env`:
   ```env
   SPOTIFY_CLIENT_ID=<your-client-id>
   SPOTIFY_REDIRECT_URI=http://127.0.0.1:8765/callback
   ```
7. Under **User Management**, confirm your own Spotify account email is authorized (Development Mode allows up to 5 users).

## First run checklist
- [ ] `python scripts/hello.py` prints `Sumo config OK!` with a redacted Client ID
- [ ] Open the Spotify desktop app on your laptop so a Spotify Connect device exists
- [ ] Run Phase 1 CLI login and capability exerciser (`scripts/spotify_cli.py`)

## Troubleshooting notes (grow over time)
- `SPOTIFY_CLIENT_ID is missing`: verify `.env` is at the repo root and has no placeholder value.
- `INVALID_CLIENT: Invalid redirect URI`: confirm the Dashboard entry matches `http://127.0.0.1:8765/callback` character-for-character (not `localhost`).
- No active device: open Spotify and play/pause any track once to wake the device.
- 403 on a playlist: playlist is not owned or collaborative.
