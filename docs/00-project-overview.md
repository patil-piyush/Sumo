# 00. Project Overview

## Vision
- A personal, voice-first music assistant that controls Spotify through natural language, understands your taste, and builds playlists on its own.
- Open-source so anyone with a Spotify Premium account can run it with their own Spotify app credentials.

## Problem
- Spotify's own voice control is limited and does not create taste-aware or mood-based playlists from free-form requests.
- Smart speakers do voice well but are not music-intelligent or customizable.

## Goals
- Hands-free control of Spotify playback and library by voice and text
- Taste-aware and prompt-aware playlist creation
- Model-agnostic: local (Ollama) by default, cloud providers optional
- Persistent memory that survives model switching
- A clean, dark, Spotify-like desktop UI
- Portfolio-grade engineering: documented decisions, tests, reproducible setup
- Learning goal: agent frameworks (LangGraph-style tool calling), voice pipelines, memory design

## Non-goals (v1)
- Supporting other music services
- Phone app, Raspberry Pi build
- Multi-user accounts (collaborative playlists are allowed since Spotify handles them)
- Lyrics, podcasts, audiobooks, social features
- Offline Hindi/Marathi speech recognition

## Target users
- Primary: the owner (personal tool)
- Secondary: developers/hobbyists with Spotify Premium who can create their own Spotify developer app

## Success criteria
- All v1 features in docs/01-scope-v1.md work end to end
- Golden command suite (docs/12) passes at the agreed threshold on the default local model
- Playlist generation: at least 80% of proposed tracks resolve to real Spotify tracks
- Voice: wake word works with moderate music playing; command-to-action latency is measured and documented
- A new user can install from the README without help
- Switching model provider does not lose or corrupt memory

## Guiding principles
- Local first: audio and memory stay on the machine
- Never invent tracks: every song must resolve through Spotify search
- Ask when unsure, act when explicit
- Isolate volatile dependencies (Spotify API, providers) behind interfaces
- Build bottom-up and test each layer before stacking the next

## Status
- Planning documents complete (2026-12-20). Next: Phase 0 and Phase 1 in docs/13-roadmap.md.
