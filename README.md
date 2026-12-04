# Vox Director (local-motion fork)

Turn one topic into a finished Vox-style paper-collage explainer: script, collage posters,
motion, voice-over and captions.

This is a fork of an MIT-licensed agent skill, rewritten to run without its original media
backend and without any video model:

- **Posters:** Higgsfield CLI, Nano Banana 2 (images may be AI-generated).
- **Motion:** all code. Apple Vision cuts each poster into its pieces (free, local); the pieces
  land back in place on the narration's words, code-drawn labels slap in, a code camera moves.
- **Voice:** ElevenLabs, one call with word timestamps.
- **Assembly:** ffmpeg. No watermark, no generated music.

What changed and why: [`LOCAL-CHANGES.md`](LOCAL-CHANGES.md). The workflow the agent follows:
[`SKILL.md`](SKILL.md).

## How it works

```
topic
  ├─ 1. beat map       pick a narrative arc, write beats.json      (gate: approve the beat map)
  ├─ 2. style          pick a theme; optional bake-off             (gate: pick the look by eye)
  ├─ 3. keyframes      one collage poster per shot                 scripts/keyframes.py
  ├─ 4. voice          one ElevenLabs call, word timestamps        scripts/audio.py
  ├─ 5. motion         every frame drawn in code                   scripts/local_clips.py
  ├─ 6. assemble       shots + narration + captions                scripts/assemble.py
  └─ final.mp4
```

## Quick start

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
higgsfield account status                       # CLI installed and logged in
export VOX_ENV_FILE=/path/to/.env               # holds ELEVENLABS_API_KEY (never printed)

mkdir -p out/mgmt-fee && cp examples/mgmt-fee-16x9.beats.json out/mgmt-fee/beats.json
VOX_DRY_RUN=1 .venv/bin/python scripts/keyframes.py out/mgmt-fee   # price it, create nothing
.venv/bin/python scripts/keyframes.py   out/mgmt-fee
.venv/bin/python scripts/audio.py       out/mgmt-fee
.venv/bin/python scripts/local_clips.py out/mgmt-fee
.venv/bin/python scripts/assemble.py    out/mgmt-fee
```

Spend is capped per project: `credit_cap` (images, in credits) and `voice_char_cap` (narration,
in characters) in beats.json.

## Requirements

- macOS 14 or later (Apple Vision cut-outs; `swiftc` from the Xcode command line tools)
- Higgsfield CLI, logged in
- ElevenLabs API key
- ffmpeg and ffprobe
- Python 3 with Pillow and numpy (`requirements.txt`)

## What's in the box

```
SKILL.md              the workflow the agent follows
AGENTS.md             entry point for non-Claude agents
LOCAL-CHANGES.md      every change from upstream
references/
  prompt-guide.md       the LOOK layer: prompt structure, vocabulary, theme presets
  beat-layer.md         narrative arcs, hooks, pacing, shot patterns
  voices.md             ElevenLabs voice settings
  models-and-gotchas.md models, costs and known problems
  local-engine.md       how the code motion works
scripts/              one script per stage, plus the provider, cut-out and key helpers
examples/             beats.json examples
```

## License

[MIT](LICENSE) © 2026 Alisa Qian
