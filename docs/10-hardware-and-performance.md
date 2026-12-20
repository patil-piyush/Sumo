# 10. Hardware and Performance

## Development machine (owner)
- Windows 64-bit laptop
- Intel Core i5-13450HX, 16 GB RAM, NVIDIA RTX 4050 Laptop GPU with 6 GB VRAM
- About 83 GB free disk at planning time

## Budget
| Component | Runs on | Approx. footprint | Notes |
|---|---|---|---|
| LLM (7-8B, 4-bit) | GPU | Most of 6 GB VRAM | Fallback to 3-4B if tight |
| Whisper small/base (int8) | CPU | 1-2 GB RAM | Move to GPU only if the LLM is small |
| Wake word | CPU | Very light | Always on |
| TTS (local) | CPU | Light to moderate | |
| Embeddings (fixed local model) | CPU | Small | Batch work off the hot path |
| Backend + UI + Spotify app | CPU/RAM | Moderate | Leave headroom |

## Rules
- Do not run LLM and a large STT model on the GPU together on 6 GB
- Warm-load the model at startup to avoid first-command delay
- Unload or reduce models if the machine is under memory pressure

## Latency targets (measure and record real values)
- Text command to Spotify action with a cloud model: under 3 s
- Local model: record actual; optimize prompts and tool count if slow
- Voice end-to-end: record actual; budget in docs/06

## Measurement plan
- Add timing at each stage (wake, VAD, STT, model, tool, TTS)
- Keep a performance log per phase in the repo
- Test with and without Spotify playing music and with other apps open

## Disk
- Track model sizes in the dev setup doc; document how to delete models
