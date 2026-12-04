# The local engine: all motion in code

No video model is used anywhere in this fork. Frames are drawn with Pillow and piped to
ffmpeg, so nothing is blocked by a content filter and every frame is exact and reproducible.

## Automated: `scripts/local_clips.py` (the standard path)

Run after `audio.py`. For each shot:

1. **Canvas.** The poster is cover-fitted to the film frame, or cropped from a sibling shot's
   poster (`"from": "a"`, `"crop": "auto"` or `[x0, y0, x1, y1]` fractions).
2. **Pieces.** `scripts/cutout.py` runs Apple Vision's foreground-instance mask (free, local,
   macOS 14+) and writes one full-frame RGBA mask per instance. Instances between 0.8% and 45%
   of the frame become pieces (biggest first, at most `max_pieces`). An instance over 45% is
   split into its connected parts after an erosion; if nothing usable is left and the mass is
   at most 80% of the frame, the whole mass lands as one piece ("settle" entrance).
3. **Backdrop.** The poster with each piece's spot blurred (radius 12). Colour and light are
   kept, so there is no dark or bright patch, and the sharp piece "focuses" the spot when it
   lands. (Upstream lesson: dimming or lightening the spot shows a patch; blurring does not.)
4. **Arrivals.** The first piece lands right after the cut; the rest are spread evenly to the
   end of the shot and snap to the nearest word onset (within 0.35 s). Entrances cycle through
   pop, slap, fly-in and drop, and every one ends at scale 1, angle 0, exactly in place, so the
   assembled frame is the original poster. Settled pieces sway slightly.
5. **Stamps.** `stamp` text is drawn in code on a torn cream label with an accent strip
   (DIN Condensed Bold) and slaps in as one more arrival. Keep `stamp_pos` off the headline.
6. **Camera.** `camera_move`: `static` (1.0 to 1.015 zoom), `push_in` (1.0 to 1.07),
   `pull_out`, `pan` and `tilt` (5% travel at 1.07 zoom), `parallax` (slow drift at 1.05), plus
   a decaying impact shake on every arrival. The frame is sampled from the full canvas, so no
   edge is ever revealed.

Pieces and masks are cached per shot under `out/<project>/layers/<shot>/`; delete that folder
after changing a poster.

### Known limits

- Big pieces leave a big blurred spot until they land. With few pieces in a long shot, a spot
  can wait 1.5 to 2.5 s. Split long beats into two shots.
- A detail crop of a 1k poster is soft above about 2x zoom.
- An auto crop can cut headline text; check the contact sheet and give an explicit crop.

## Manual: hand-placed elements (advanced)

When you want to choreograph every piece yourself:

### 1. `extract_elements.py`: cut the poster into pieces
Reads `<project>/elements_spec.json` (example: `examples/cr7-act.elements_spec.json`):
```json
{"card": "<poster.png>",
 "elements": [
   {"name": "hero",  "bbox": [x0,y0,x1,y1], "mode": "cutout", "erase": [[x0,y0,x1,y1]]},
   {"name": "title", "bbox": [x0,y0,x1,y1], "mode": "crop"}
 ]}
```
- `crop`: rectangle kept as-is (newspaper strips, text blocks).
- `cutout`: crop, then local background removal (`cutout.remove_bg`, Apple Vision).
- `erase`: optional feathered regions to delete after the cut-out, in CARD coords (when the
  cut-out drags in a neighbour that is animated separately).
- Pick bboxes by overlaying a labeled grid on the poster and reading coordinates.

### 2. `motion.py`: animate the pieces
- **`Layer(img, keys, sway, pulse, shadow)`**: `keys` is a list of `dict(t, x, y, s, r, a, e)`
  (time, centre, scale, rotation, alpha, easing).
- **Easings:** `smooth`, `in`, `out`, `back` (settle with overshoot), `bounce`.
- **Entrances:** `fly_in`, `slap`, `drop`, `pop_settle`.
- **VFX:** `starburst`, `Confetti`. **Camera:** `cam()` (slow zoom plus impact shake).
- `motion.py`'s own `render()` is upstream's one hard-coded demo act; use its primitives for
  your own act.

Scripts: `extract_elements.py`, `motion.py`, `confetti.py` (overlay clip generator) and
`kenburns.py` (a plain ffmpeg zoom per shot; simplest, but a slow zoom alone usually reads as
dead air on shots longer than about 4 s).
