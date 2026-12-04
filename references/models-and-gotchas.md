# Models & Gotchas

Read this before debugging. Everything here was seen on a real run (2026-12-04) unless it says
otherwise.

## Models (check them live)

`higgsfield model list --image` lists the image models; `higgsfield model get <job_type>`
shows a model's params and allowed values.

| Job | Model | Cost | Note |
|---|---|---|---|
| Collage poster | `nano_banana_flash` (Nano Banana 2) | 1.5 credits at 1k, 2 at 2k | default; renders headline text well; 16:9 at 1k is 1376x768 |
| Poster, cheaper | `nano_banana_2_lite` | 1 credit | 1k only; `resolution` is refused, so the provider drops it |
| Cut-outs | Apple Vision `VNGenerateForegroundInstanceMaskRequest` | free | local; `scripts/cutout.swift` |
| Narration | ElevenLabs `eleven_v4`, `/with-timestamps` | per character | one call per film |

Higgsfield also has `image_background_remover` (1 credit). It is not used: Vision is free.

## Higgsfield CLI

1. **Price first, always.** `higgsfield generate cost <job_type> --prompt ... --<param> <value>`
   is free and refuses unknown params (`Unknown params: bogus`, exit 4) and bad values
   (`Invalid values: aspect_ratio=7:3 (allowed: ...)`). The provider prices every job this way
   before creating it, so a bad param never costs a credit.
2. **`generate create --json` returns a bare JSON list of job ids**, e.g.
   `["f3bd21cf-..."]`. (The first run here missed that shape: the job was created and billed,
   the id was lost, and it had to be recovered by hand. The provider now books the cost before
   it creates the job.)
3. **`generate get <id> --json`** gives `status` (`in_progress` while running, `completed` when
   done) and `result_url` (a PNG on a CDN). Unknown statuses are treated as pending.
4. A local path passed as a media flag (`--image`, `--image-references`) is auto-uploaded, even
   on a `cost` call.
5. `higgsfield account status --json` holds the account email as well as the credits: print
   only the credits.

## Higgsfield API and Kie.ai (providers `higgsfield_api`, `kie`)

1. **The API may say the balance is too low while the CLI still has app credits.** Seen on
   2026-12-04: two Seedream jobs ($0.054) failed with "Your credit balance is too low", while a
   $0.015 Z-Image job went through minutes later. The failure is free; the provider books a
   refund row and does not resubmit it.
2. **Z-Image Turbo failed on the full collage prompt** (1,723 characters, "Generation failed",
   twice) and worked on a short plain prompt. Cause unknown; the default model is Seedream.
3. **Nano Banana is not on the Higgsfield API.** `nano-banana-2/text-to-image`,
   `nano-banana-pro` and `nano-banana-pro/edit` answer 503 `model_disabled` on the estimate
   call; `GET /models` does not list them. Use the CLI or Kie for Nano Banana.
4. **The API ignores unknown body fields.** To learn a model's fields, send a wrong type to the
   free estimate call: a known field is refused with its allowed values. The Seedream and Qwen
   edit endpoints take no `aspect_ratio`; text-to-image Seedream takes no `image_urls`.
5. **Image estimates answer `{"usd": "0.054"}`**, a string. The provider reads it.
6. **Kie ids have no `google/` prefix for Nano Banana 2**: `nano-banana-2`, `nano-banana-2-1`.
   Kie's resolution values are upper case (`1K`); its default output is jpg, so the provider
   asks for png.

## Apple Vision cut-outs

- Vision returns one instance per salient object: people and distinct objects on a flat
  background come out clean (2 or 3 instances per poster here, 6 to 34% of the frame each).
- When the collage's pieces overlap into one solid mass, Vision returns that mass as ONE
  instance (58% and 60% of the frame on 2 of the 6 posters made here). Eroding the mask does not split
  pieces that truly overlap. `local_clips.py` then lands the whole mass as one piece. Asking the
  image model for "some flat background visible between the pieces" helps but is not obeyed
  every time.
- On a frame with a blurred border (a fitted 9:16 card), the whole card is one instance.

## Poster prompts

- **Keep the headline out of the bottom fifth.** Captions are burned in there; a headline in
  that band collides with them. `keyframes.py` adds this to every title shot.
- **Numbers belong in code stamps**, not in the image: the image model may misspell a figure,
  code never does.
- **Check every crop for cut text.** An auto crop centred on the biggest piece can slice
  through the headline; give an explicit `crop` instead.
- Each re-roll is a new paid image. Look at the poster before rendering motion.

## ElevenLabs

- `POST /v1/text-to-speech/<voice_id>/with-timestamps` returns base64 audio plus a character
  alignment. `audio.py` groups characters into words and maps beats by word count, so text
  normalisation in the alignment cannot shift a beat boundary.
- Tempo (atempo) is applied after synthesis; timestamps are divided by the tempo to match.
- One call for the whole film keeps the voice's natural pauses between beats.

## ffmpeg

- Captions are Pillow PNGs composited with `overlay`, so a build without libass or drawtext
  works.
- Frame counts are computed from absolute times (`round(t * fps)`) so shots never drift
  against the narration.
- Extract frames for checking with `-vf format=yuvj420p` (mjpeg refuses full-range YUV).

## Cost of the smoke test (2026-12-04)

A 22.9 s, 16:9 film: 6 Nano Banana 2 images (5 posters plus 1 re-roll) = 9 credits; 375
ElevenLabs characters; motion and assembly free (about 1 to 2 minutes of local render).
