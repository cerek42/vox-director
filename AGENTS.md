# Vox Director: Agent Guide

This repository is an **agent skill**: a self-contained workflow that turns one topic into a
finished Vox-style paper-collage video (script, collage posters, code motion, voice-over,
captions). Any coding agent that can read instructions and run scripts can drive it.

## How to use it (for the agent)

1. Read **`SKILL.md`**: the full workflow, the two human approval gates and the spend caps.
2. Before writing any prompt, read **`references/`** (prompt structure, the theme bank, the
   narrative-beat library).
3. Work one project at a time under `out/<project>/`, driven by a single `beats.json`. Run
   the stages in **`scripts/`** in order:
   `keyframes.py -> audio.py -> local_clips.py -> assemble.py` (optional `style_bakeoff.py` first).

## Requirements

- The `higgsfield` CLI, logged in (images)
- `ELEVENLABS_API_KEY` in the environment, a `VOX_ENV_FILE`, or the repo `.env` (voice)
- `ffmpeg`, `ffprobe`, and `swiftc` on macOS 14+ (local cut-outs)
- Python 3 with Pillow and numpy

## Agent notes

- No stage calls a video model. Keep it that way: all motion is code.
- Never raise `credit_cap` or `voice_char_cap` without the owner's go.
