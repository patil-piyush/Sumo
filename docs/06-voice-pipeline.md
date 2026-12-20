# 06. Voice Pipeline

## Why in Python and not in the browser
- Browser speech recognition is unreliable inside desktop shells
- Wake word must work when the window is hidden
- A Python pipeline is reusable on Raspberry Pi later and is already offline

## Stages
- Microphone capture (continuous, small frames)
- Wake word detection (openWakeWord or Porcupine; final choice in Phase 5)
- Voice activity detection to find start/end of speech
- Speech-to-text: faster-whisper, English model, CPU int8 by default
- Agent turn
- Text-to-speech: local engine (for example Piper); voice selectable in settings
- Output through speakers with volume ducking logic

## States
- Idle (listening for wake word) -> Listening -> Transcribing -> Thinking -> Speaking -> Idle
- UI shows the current state; a visible mic indicator is always shown when the mic is active

## The echo problem (music drowning out the mic)
- When the wake word fires: lower Spotify volume immediately, restore after the turn
- Recommend headphones for best results; tune wake sensitivity
- Optional later: acoustic echo cancellation
- Push-to-talk (hotkey/button) is built first and stays as a fallback

## Wake phrase guidance
- Pick a distinctive, 3-4 syllable phrase to reduce false triggers
- Custom wake phrases may require training or a different engine; decide in Phase 5 (open question)

## Latency budget (targets to measure, not promises)
- Wake detection to listening: instant (under 300 ms)
- End of speech to transcript: about 1 second on CPU with a small model
- Agent turn: depends on model (see docs/10)
- TTS start: under 1 second

## Hardware allocation (see docs/10)
- STT and TTS on CPU; LLM on GPU by default

## Languages
- v1 voice: English
- v2: larger multilingual model for Hindi and Marathi commands; song names in other scripts are handled by search

## Privacy
- Audio is processed locally, held only in memory, never written to disk by default
- No cloud STT/TTS in v1

## Testing
- Recorded sample commands for repeatable STT tests
- False-trigger test over an hour of ambient audio
- Wake test at several music volume levels
