# Developer Setup (to be completed in Phase 0)

## Prerequisites
- Windows 10/11, Git
- Python (version pinned in the repo), a virtual environment tool
- Node.js for the UI
- Spotify Premium account
- Ollama installed with the chosen model pulled (about 5 GB; mind disk space)
- Working microphone and speakers/headphones
- Later: Rust toolchain (Tauri)

## Spotify app setup
- Create an app in the Spotify developer dashboard
- Add the redirect URI (**VERIFY** accepted format)
- Note the client ID; no secret is needed (PKCE)
- Add your account under the app's allowed users if required in Development Mode

## First run checklist
- Copy the example env file and fill in the client ID
- Log in to Spotify through the app and confirm tokens are stored
- Open the Spotify desktop app so a device is available
- Run the Phase 1 capability script
- Check Ollama responds

## Troubleshooting notes (grow over time)
- No active device: start playback once in the Spotify app
- 403 on a playlist: not owned/collaborative
- Mic not detected: check Windows privacy settings and default input device
- Out of VRAM: use a smaller model or move speech to CPU
