---
name: vox-director
description: >
  Turn ONE topic into a finished Vox-style paper-collage explainer or short ad: script,
  collage posters, motion, voice-over and captions. Posters come from an image model
  (Higgsfield CLI by default, or the Higgsfield API or Kie.ai); every bit of motion is drawn
  in code (no video model);
  the narrator is ElevenLabs; ffmpeg assembles. Use it whenever the user wants a "Vox style"
  video, a paper or torn-paper collage animation, a "motion collage", or a narrated explainer
  built from collage posters, even if they don't say "Vox". Two input modes: a topic
  (standard) or one photo of a person or product anchored into the collage (C-roll, kept but
  untested in this fork).
  Triggers: "vox video", "collage video", "motion collage", "paper collage explainer",
  "make a collage ad", "turn this topic into a collage video".
---

# Vox Director (local-motion fork)

Turn a one-line topic into a finished **Vox-style paper-collage video**: each beat is a
torn-paper collage poster that assembles itself on screen, with a narrator and captions.

The look is the modern editorial paper collage: hand-cut paper cut-outs, torn edges, tape,
halftone dots, newspaper clippings, bold flat color per beat, big cut-out headlines.

This fork never calls a video model. Images may be AI-generated; everything that moves is code.
See `LOCAL-CHANGES.md` for what changed from upstream.

## The core idea (read this first)

1. **The look is born in the IMAGE step.** Each beat is a finished collage *poster* made by a
   text-to-image model, headline text baked in. If the poster is not a rich, layered collage,
   nothing downstream will save it. Before writing any image prompt, read
   `references/prompt-guide.md` (section 1 and the theme presets in section 5).
2. **The motion is added in code** (`scripts/local_clips.py`). Apple Vision cuts each poster
   into its foreground pieces (free, local). The pieces' spots are blurred on the backdrop,
   then each piece lands back in place (pop, slap, fly-in, drop) on the narration's words, so
   the finished frame is the original poster. Code-drawn labels ("2% A YEAR") slap in for
   numbers and key terms. A code camera (push, pull, pan, tilt, parallax, impact shake) runs
   on top. Posters whose pieces sit apart on the flat background move best, so `keyframes.py`
   asks for that.

## Prerequisites (check, don't skip)

- `higgsfield account status` works (the Higgsfield CLI is installed and logged in). Images bill
  the account's credits.
- Only for `"provider": "higgsfield_api"` or `"kie"`: the motion library is installed
  (`~/.config/motion-library/root` names it) and `HIGGSFIELD_API_KEY` or `KIE_API_KEY` is set
  (same lookup as the ElevenLabs key below, then the library's own lookup).
- `ELEVENLABS_API_KEY` is set in the environment, or in a file named by `VOX_ENV_FILE`, or in
  a `.env` at the repo root. Scripts read it at runtime and never print it.
- `command -v ffmpeg ffprobe swiftc` (swiftc builds the Vision cut-out tool once; macOS 14+).
- Python deps in a local venv: `uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt`.
  Run every script as `.venv/bin/python scripts/<stage>.py out/<project>`.

## Spend guards (they are hard stops)

- **Images:** every paid job is priced first with the free `higgsfield generate cost` call and
  booked to `out/<project>/spend.jsonl`. A job that would take the project past `credit_cap`
  (beats.json, else env `VOX_CREDIT_CAP`, else 20) is refused before it is created.
  `VOX_DRY_RUN=1` prices and validates every request and creates nothing. Stalled jobs are
  never resubmitted (they may still bill); failed jobs are resubmitted once, through the cap.
  The `higgsfield_api` and `kie` providers bill in USD instead: see "Choosing a provider".
- **Voice:** characters are counted before the one ElevenLabs call and refused above
  `voice_char_cap` (beats.json, else env `VOX_VOICE_CHAR_CAP`, else 1000). No automatic retry.
  A re-run with the same text reuses the saved audio and costs nothing.
- **Free dry run of the whole pipeline:** stand-in posters (set `keyframe_path` by hand) plus
  `audio.py --placeholder` (macOS `say`) lets you render, assemble and check pacing before
  spending anything.

## Standard workflow (topic to film)

Every stage is one script, all driven by one `out/<project>/beats.json`.

1. **Topic to beat map.** Read `references/beat-layer.md` and pick a narrative `arc`
   (`how_it_works` for explainers, `timeline` for history, `pas`/`bab` for ads, ...). Write
   `beats.json`: beat 1's headline is a hook of 3 seconds or less; 20 to 30 s films need 5 or
   6 beats, about 70 words. Each beat has `narration`, `title_en`, `bg`, `feel`, `hook` and
   `shots`. **This is the first mandatory approval gate:** show the user the beat map before
   generating anything. Example: `examples/mgmt-fee-16x9.beats.json`.

2. **Visual style.** Pick a `theme` from `styles.THEME_PRESETS` (`american-retro`,
   `swiss-modern`, `punk-zine`, `soviet-constructivist`, `wpa-propaganda`, `70s-groovy`,
   `chinese-ink`, `atomic-age`, `newsprint-editorial`, `gilded-deco`) that fits the topic's
   era, culture and tone, or compose a custom one from the prompt-guide dimensions. Match the
   topic, not the language. Optional bake-off (one image per theme, priced and capped):
   `scripts/style_bakeoff.py out/<project> newsprint-editorial,american-retro,swiss-modern`.
   Let the user pick by eye.

3. **Keyframes.** `scripts/keyframes.py out/<project>`: one poster per shot with
   `nano_banana_flash` (Nano Banana 2, 1.5 credits at 1k), headline baked in. Shots with a
   `keyframe_path` already on disk are skipped (never paid twice). Shots with `"from": "a"` are
   code crops of a sibling poster and cost nothing. **Look at every poster** before going on;
   re-roll a weak one by moving its file away and re-running (each re-roll is a new paid image).

4. **Voice.** `scripts/audio.py out/<project>`: the whole narration in ONE ElevenLabs call with
   character timestamps. Writes `audio/narration.mp3`, `audio/words.json`, each beat's time span
   (`span_start`, `span_end`, `word_times`) and each shot's `dur`. The visuals follow the real
   audio, never the script. No music is generated; `music_path` takes a local, licensed track.

5. **Motion.** `scripts/local_clips.py out/<project>`: draws every frame (Pillow piped to
   ffmpeg). Per shot: `camera_move` (`static`, `push_in`, `pull_out`, `pan`, `tilt`,
   `parallax`; vary it across neighbouring shots, `static` on the payoff), optional `stamp`
   text and `stamp_pos` (fractions of the frame; keep it off the headline), optional `crop`.
   Free to re-run.

6. **Assemble.** `scripts/assemble.py out/<project>`: shots end to end on the narration's
   timeline, the narration track, per-beat captions as Pillow PNGs. Output
   `out/<project>/final.mp4`. No watermark.

7. **Verify.** You cannot watch an mp4: make a contact sheet and look at it.
   `ffmpeg -i final.mp4 -vf "fps=1,scale=480:-1,tile=4x6" -frames:v 1 sheet.jpg`
   Check for: text cut by a crop, a stamp covering a headline, a headline in the bottom
   caption band, a blurred spot that waits too long, any frame where nothing has arrived for
   more than about 3 seconds. A dead-air checker that counts on-screen events is worth running
   if you have one.

### Cadence

- Shots run about 2.5 to 3.5 s. A slow camera move alone is not an event; something new must
  arrive every 2 to 3 seconds.
- A beat longer than about 4 s gets a second shot: `{"id": "b", "from": "a", "crop": "auto"}`
  punches in 1.6x on the biggest piece, or give `"crop": [x0, y0, x1, y1]` as fractions.
  Check that a crop does not cut headline text. A crop of a 1k poster is soft above about 2x.
- Numbers and key terms go in `stamp`, not in the image prompt: code text is always right.

## C-roll mode (one photo into the collage): kept, untested in this fork

`scripts/croll_keyframes.py out/<project>` uploads the photo once (`higgsfield upload`) and
generates one anchored poster per shot with Nano Banana 2 and the photo as an image reference.
Beats.json adds `"mode": "croll"`, `"anchor_photo"`, `"croll_subject"` (`portrait` or
`product`) and `subject_wardrobe` or `subject_desc`; set `"title": false` on shots. Then run
`audio.py`, `local_clips.py`, `assemble.py` as usual. The code engine never redraws the photo.
Price it with `VOX_DRY_RUN=1` first; no credits were spent testing it.

## Removed in this fork

Video-model motion (`clips.py`), A-roll (talking-head re-style), host mode (lip-synced
presenter), voice cloning, music generation, the Atlas Cloud backend and the watermark. They
all needed a video, lip-sync or music model, or the Atlas key.

## beats.json schema

```json
{
  "project": "my-film", "topic": "...", "language": "en",
  "aspect": "16:9",                     // 16:9 | 9:16 | 1:1 | 3:4 | 4:3
  "style": "collage",
  "provider": "higgsfield_cli",         // higgsfield_cli | higgsfield_api | kie
  "image_model": "nano_banana_flash",   // the provider's id, or "default" / "cheap"
  "image_resolution": "1k",             // 1k | 2k | 4k (2k is 2 credits)
  "credit_cap": 15,                     // higgsfield_cli: hard cap for this project's images, in credits
  "usd_cap": 1.0,                       // higgsfield_api, kie: hard cap for this project's images, in USD
  "video": "vox-my-film",               // higgsfield_api, kie: id on the shared ledger (default vox-<folder>)
  "voice_char_cap": 600,                // hard cap for the narration, in characters
  "theme": "newsprint-editorial",       // the LOOK layer (styles.THEME_PRESETS)
  "arc": "how_it_works",                // the STORY skeleton (beat-layer.md)
  "engine": "local",                    // asks keyframes.py for separable pieces
  "voice": {"voice_id": "TX3LPaxmHKxFdv7VOQHJ", "model": "eleven_v4",
            "stability": 0.45, "similarity": 0.8, "style": 0.2, "tempo": 1.1},
  "music_path": "path/to/licensed.mp3", // optional; never generated
  "mix": {"music": 0.35, "voice": 1.0},
  "caption_style": "white",             // white | paper
  "captions": true,
  "end_hold": 0.8,                      // seconds of picture after the last word
  "fps": 24, "max_pieces": 5,
  "beats": [
    {
      "id": 1, "title_en": "WIN OR LOSE", "bg": "mustard yellow", "feel": "confident",
      "hook": "surprising_claim",
      "narration": "Most private equity funds charge a fee, win or lose.",
      "shots": [
        {"id": "a", "dur": 1, "title": true, "camera_move": "push_in",
         "scene": "...the layered paper cut-outs for this poster...",
         "stamp": "2% A YEAR", "stamp_pos": [0.72, 0.22]},
        {"id": "b", "dur": 1, "from": "a", "crop": "auto", "camera_move": "static"}
      ]
    }
  ]
}
```
`dur` on a shot is a weight: `audio.py` shares the beat's measured span among its shots in
that proportion (the plan is kept as `dur_plan`).

## Choosing a provider

Set `"provider"` in beats.json; every image stage uses it. There is no command-line flag.

| Provider | Bills | `default` model | `cheap` model | References |
|---|---|---|---|---|
| `higgsfield_cli` (default) | app credits | `nano_banana_flash` (Nano Banana 2), 1.5 credits | `nano_banana_2_lite`, 1 credit | `image_references` |
| `higgsfield_api` | API wallet, USD | `bytedance/seedream/v5.0/pro/text-to-image`, $0.054 | `z-image/turbo`, $0.015 (no references) | routed to `.../pro/edit` |
| `kie` | Kie credits, USD | `nano-banana-2`, $0.04 | `nano-banana-2-1`, $0.02 | `image_input` |

Prices are at 1k. `"image_model": "default"` or `"cheap"` picks the row's model, and the
Higgsfield CLI ids (`nano_banana_flash`, `nano_banana_2_lite`) map to the same class on the
other two, so switching providers needs one edit. Nano Banana 2 is not on the Higgsfield API
(it answered `model_disabled` on 2026-12-04): for Nano Banana use the CLI or Kie.

- Pick `higgsfield_cli` unless the app credits are low. Pick `kie` for Nano Banana billed in
  USD (a full collage poster was made this way). Pick `higgsfield_api` for Seedream or cheap
  Z-Image drafts; so far it has made one plain Z-Image test picture, no collage poster, and
  Seedream refused for a low API balance while the app still had credits.
- `higgsfield_api` and `kie` go through the motion library's clients: each image is priced
  first, refused past `usd_cap` (beats.json, env `VOX_USD_CAP`, default $1.00) or past the
  library's caps (per call, per video, per day, PAUSE file), and booked to the library's
  shared ledger under `"video"` as well as to `out/<project>/spend.jsonl`. Kie's balance is
  checked before each image.
- These two skip the library's interactive "type yes" step, so get the owner's yes to the
  `VOX_DRY_RUN=1` total before the paid run.

## Models (check them live)

`higgsfield model list --image` lists image models; `higgsfield model get <job_type>` shows a
model's params; `higgsfield generate cost <job_type> --prompt "..." --aspect_ratio 16:9`
prices a request for free and rejects bad params.

Higgsfield CLI (the other two providers: see "Choosing a provider"):

| Job | Model | Cost |
|---|---|---|
| Collage poster | `nano_banana_flash` (Nano Banana 2) | 1.5 credits at 1k, 2 at 2k |
| Poster, cheaper | `nano_banana_2_lite` | 1 credit, 1k only |
| C-roll poster | `nano_banana_flash` + `image_references` | as above |
| Cut-outs | Apple Vision (`scripts/cutout.py`) | free, local |
| Narration | ElevenLabs `eleven_v4`, voice "Liam" by default | per character |

Read `references/models-and-gotchas.md` before debugging a failure.

## Advanced: hand-placed element motion

For full manual control (your own bounding boxes and keyframes per piece), use
`scripts/extract_elements.py` (crop plus local Vision background removal) and the primitives in
`scripts/motion.py` (Layer, `fly_in`, `slap`, `drop`, `pop_settle`, starburst, confetti, camera
shake). `references/local-engine.md` explains the method. `local_clips.py` is the automated
version of the same idea.
