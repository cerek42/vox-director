# Local changes

- **Upstream:** https://github.com/Alisa0808/vox-director @ `6a85a7c341610442a6a5b1885e6e0217ab82a11f`
- **Fork:** https://github.com/cerek42/vox-director, branch `luka-local`
- **Date:** 2026-12-04
- **License:** MIT, `LICENSE` unchanged.

## Why

Luka, 2026-12-04: "instead of using the Atlas Cloud Key, you can rewrite the skill to use
anything else like Higgsfield CLI, Higgsfield API, Kie or whatever. ... we're going to use the
same 11Labs key for this."

Standing rules for this format: AI-generated images are fine, but everything that moves must
be code. No AI video clips, no image-to-video, no lip-synced hosts. No generated music beds.

## Changes

### Backend
- Removed the Atlas Cloud backend entirely (`scripts/atlas_cloud.py`, the `AtlasCloudProvider`,
  every `ATLASCLOUD_API_KEY` check and signup link). Nothing on it could be tested without the
  key, and it carried the vendor links.
- New `scripts/higgsfield_cli.py`: a thin client for the logged-in `higgsfield` CLI (`cost`,
  `create`, `get`, `upload`, `balance`, `download`). Handles the CLI's create response, a bare
  JSON list of job ids.
- `scripts/provider.py` rewritten: `HiggsfieldCLIProvider` is the default and only backend.
  Default model `nano_banana_flash` (Nano Banana 2, 1.5 credits at 1k); `nano_banana_2_lite`
  (1 credit) works via `image_model`. Old upstream model ids in beats.json map to Higgsfield
  job types. `submit_video`, `submit_audio` and `remove_bg` are gone from the interface.
- Hard spend cap: every image is priced with the free `generate cost` call, booked to
  `out/<project>/spend.jsonl` before it is created, and refused if it would pass `credit_cap`
  (beats.json, env `VOX_CREDIT_CAP`, default 20). `VOX_DRY_RUN=1` prices and validates without
  creating anything.
- `run_jobs`: never resubmits a stalled job (it may still bill); resubmits a failed job at most
  once, through the cap; a refused or failed create no longer abandons the rest of the batch.
- No Kie provider (optional; not added).

### Background removal
- New `scripts/cutout.swift` + `scripts/cutout.py`: free, local cut-outs with Apple Vision
  (`VNGenerateForegroundInstanceMaskRequest`, macOS 14+). The Swift source is compiled once into
  `.cache/cutout` (gitignored). Checked before choosing it: no rembg or other local remover was
  installed; Higgsfield's `image_background_remover` costs 1 credit.
- `scripts/extract_elements.py` uses it instead of the paid `youchuan` remover.

### Motion (no video model anywhere)
- Removed `scripts/clips.py` (image-to-video), `aroll_clips.py`, `aroll_assemble.py`,
  `asr_beats.py` (A-roll: video-edit models plus Atlas speech-to-text), `host.py`,
  `host_plates.py`, `host_clips.py`, `lipsync_score.py` and `references/host-mode.md` (host mode:
  lip-synced presenter).
- Removed `scripts/mg_scrapbook.py`: hard-coded to one celebrity tribute (9:16, five cards,
  fixed title), built on per-beat Atlas audio and a generated music bed.
- New `scripts/local_clips.py`, the standard motion stage: Vision cuts each poster into its
  pieces, their spots are blurred on the backdrop, each piece lands back in place (pop, slap,
  fly-in, drop, or "settle" for one big mass) on the narration's word onsets, code-drawn
  `stamp` labels slap in, and a code camera (static, push_in, pull_out, pan, tilt, parallax,
  impact shake) runs on top. Pieces use no overshoot easing (a dip below full size or a
  position overshoot would show the blurred spot); only the stamps snap with overshoot. Shots can be code crops of a sibling poster (`from`, `crop`), so a
  detail shot costs no image. Instances over 45% of the frame are split into connected parts;
  a solid collage mass up to 80% lands as one piece.
- `scripts/motion.py` (engine primitives) and `scripts/confetti.py` unchanged;
  `scripts/kenburns.py` kept as the plain ffmpeg option (doc and usage only).

### Voice
- `scripts/audio.py` rewritten for ElevenLabs: the whole narration in ONE
  `/with-timestamps` call, word timestamps in `audio/words.json`, beat spans measured on the
  real audio, shot durations shared from those spans. The key (`ELEVENLABS_API_KEY`) is read at
  runtime from the environment, `VOX_ENV_FILE` or the repo `.env` (`scripts/envkeys.py`) and
  never printed or written.
- Voice: the owner's voice profiles have no "Chris" entry, so the default is the approved
  "liam" profile (stock voice `TX3LPaxmHKxFdv7VOQHJ`, `eleven_v4`, stability 0.45,
  similarity 0.8, style 0.2, tempo 1.1; timestamps scaled by the tempo).
- Character cap `voice_char_cap` (default 1000), checked before the call, no automatic retry,
  same text reuses the saved audio. `--placeholder` makes a free macOS `say` stand-in for dry
  runs.
- Removed: xai TTS, voice cloning (seed-audio), and music generation (minimax). `music_path`
  takes an optional local, licensed track; it is never generated.

### Keyframes and prompts
- `keyframes.py`, `style_bakeoff.py`, `croll_keyframes.py` go through the new provider; a shot
  with a poster already on disk is never paid for again; download keeps the real file type.
- `keyframes.py` adds two prompt lines: ask for separable cut-out pieces (the code engine needs
  them) and keep the headline out of the bottom fifth (the caption band).
- `croll_keyframes.py`: photo uploaded with `higgsfield upload`, passed as `image_references`;
  the video-stage FREEZE line is gone (no video stage). Kept, untested: dry-run only.
- `styles.py`: removed the video aspect routing and the Atlas image-param mapping.

### Assembly and branding
- `scripts/assemble.py` rewritten: shots laid on the measured narration timeline with exact
  frame counts, one continuous narration track normalised to -16 LUFS, optional ducked
  `music_path`, no BGM required.
- Watermark removed: the overlay step in `assemble.py` and `render_watermark()` in
  `text_overlay.py`.
- Removed vendor links, credits and upsells: README (badges, Atlas links with tracking
  parameters, social credits), `AGENTS.md`, `llms.txt`, `package.json` (description, keywords,
  homepage), model docs. The MIT copyright line stays.
- Removed `README.zh.md` and `SKILL.zh.md` (Atlas instructions; not maintained in this fork),
  `vox-director.skill` (a zip of the old skill) and `assets/` (showcase films and thumbnails
  made with video models; the frames checked carry the burned-in "Made with Atlas Cloud" mark).

### Docs and examples
- `SKILL.md`, `README.md`, `AGENTS.md`, `llms.txt` rewritten for this pipeline.
- `references/models-and-gotchas.md`, `voices.md`, `local-engine.md` rewritten;
  `prompt-guide.md` sections 2 to 4 and the C-roll freeze note replaced; `beat-layer.md`
  element-motion section replaced.
- `examples/`: removed `ronaldo-9x16-kling.beats.json` (real celebrity through a video model);
  stripped Atlas, video-model, music, watermark and generated-path fields from the others; added
  `mgmt-fee-16x9.beats.json` (the smoke test). `cr7-act.elements_spec.json`: card path made
  relative.
- New `requirements.txt` (Pillow 12, numpy) for a local `uv` venv.

## Smoke test (2026-12-04)

"What a management fee is in private equity", 16:9, `newsprint-editorial` theme.
- Film: 22.9 s, 1920x1080, 24 fps, 7 shots from 5 generated posters (2 shots are code crops).
- Spend: 9 Higgsfield credits (6 images: 5 posters plus 1 re-roll of poster 5); 375
  ElevenLabs characters, one call.
- Dead-air check (an external idle-gap tool): 0 gaps of 2.5 s or more, 0 fails, at the
  default and at a stricter setting. Counting only cuts and piece landings (camera ignored),
  the longest wait mid-film is 2.25 s.
- Narration level after loudness normalisation: mean -17.4 dB, max -1.4 dB.

## Not done or not tested

- Kie provider: not added.
- C-roll and the style bake-off: requests validated with `VOX_DRY_RUN=1`, no image generated.
- `extract_elements.py` and `kenburns.py`: not run.
- `nano_banana_2_lite`: priced (1 credit) but not generated.
