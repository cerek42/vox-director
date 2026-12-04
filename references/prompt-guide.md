# Prompt Guide — the heart of the Vox collage look

The image prompt decides whether the film reads as a real Vox collage or a flat poster.
In this fork there is no motion prompt: all motion is code (`references/local-engine.md`), and
the code can only move the pieces the image actually has. So the image prompt carries
everything.

This one file is the whole **LOOK layer** — the prompt *structures*, the *vocabulary* that
fills them, and the ready-made *theme presets*. (The **STORY layer** — narrative arcs, pacing,
shot patterns — is its counterpart `beat-layer.md`.)

Everything below sits on top of the **common Vox constraints** (never drop these):
> torn/scissor-cut paper edges · tape · halftone dots · newspaper clippings · paper-stencil
> shapes · real paper drop-shadows · bold flat color · PRINTED/illustrated cut-outs · **NOT
> 3D, NOT CGI, NOT photoreal** · keep print grain · headline text baked in **"quotes"**.

- [1. Image prompt — structure + vocabulary](#1-image-prompt)
- [2. Video prompt: removed in this fork](#2-video-prompt)
- [3. Why layering the image is what unlocks good motion](#3-layering)
- [4. Real people](#4-real-people)
- [5. Theme presets — combine the dimensions](#5-themes)

---

## 1. Image prompt

The collage look is *born here*. On the standard (whole-poster-animation) path this single
image carries the entire aesthetic, so invest in it. Structure every image prompt in 5 parts:

```
[1 STYLE BLOCK — identical on every beat]
  Mixed-media hand-cut PAPER COLLAGE, editorial zine style. Torn/scissor-cut paper edges,
  tape corners, halftone print dots, newspaper clippings, paper-stencil shapes, real paper
  drop shadows. Figures are PRINTED-texture cut-outs of real imagery (photo / woodblock /
  mural), NOT CGI, NOT a 3D render — keep print grain and paper imperfections. High-contrast.

[2 SCENE — describe as SEPARATE cut-out pieces]
  SCENE as layered paper cut-outs: {main subject}, {a prop}, {a text strip}, {a decorative
  scrap}; elements have clear edges, distinct layers, each with its own drop shadow.

[3 BACKGROUND — one bold flat color]
  on a bold flat {bg color} paper background.

[4 HEADLINE — baked in, short + bold]
  A torn-paper banner with a big bold headline "{TITLE}" (+ small subtitle), plus a red seal.

[5 TECH]
  aspect ratio {16:9|9:16|3:4}, 2k resolution.
```

### Techniques
- **Reuse the style block verbatim on every beat.** Only the scene, bg color and headline
  change. This is what makes 6 different beats feel like one film.
- **Describe distinct pieces with visible edges + shadows.** Two reasons: it looks assembled
  (collage, not a smooth painting), and it gives the *video* model separable layers to
  parallax (see §3). A blended scene can only be panned as one flat plane.
- **Bake the headline text into the image** — image models render crisp text; video models
  smear it. Keep it short, bold, 2–3 words.
- **Bold flat background color, one per beat.** Busy backgrounds muddy the cut-out silhouettes
  and kill the Vox punch. Let the palette travel across beats to carry mood (see the color
  axis below): e.g. aged sepia → bold pop colors → champion gold.
- **Say "NOT 3D / NOT CGI, printed texture, keep grain"** or the model drifts toward smooth
  render-CGI and loses the paper feel.
- **2k** so cut-outs stay crisp if scaled/animated.
- Keep a **consistent paper-texture language** across beats (edge roughness, halftone
  density); color can change, texture shouldn't.

### Worked example (2008 "KING OF EUROPE" beat, deep-red)
> Mixed-media hand-cut PAPER COLLAGE, editorial zine style; torn edges, tape, halftone dots,
> newspaper clippings, paper-stencil texture, real drop shadows; PRINTED-texture cut-outs, NOT
> 3D/CGI, keep print grain. SCENE as layered paper cut-outs: a roaring footballer in a red
> kit, a gold trophy, a big cut-out "7", a torn "KING OF EUROPE" newspaper strip, a club
> crest, scattered geometric scraps — clear edges and drop shadows. Bold flat deep-red paper
> background. Torn-paper banner headline "KING OF EUROPE" + small subtitle, red seal. 3:4, 2k.

### The image dimensions (pick one term per axis to fill the structure)
The style block above is the default. To differentiate a topic — or compose a custom theme —
choose a term from each axis. (⭐ = the strongest theme levers.)

| Dimension | Controls | Vocab bank (mix & match) |
|---|---|---|
| **Medium/technique** | the strongest style lever | paper collage · torn-paper collage · photomontage · screenprint · **risograph** · letterpress · linocut/woodcut · lithograph · halftone print · gouache · flat vector · photocopy/xerox · rubber-stamp |
| **Art movement / era** ⭐ | single best "theme knob" — shifts palette+type+layout at once | Swiss/International Typographic · Bauhaus · mid-century modern · Russian Constructivism · Dada photomontage · Pop Art · psychedelic '60s · punk zine · Memphis · Art Deco · WPA/vintage travel poster · Soviet · atomic-age · retro-futurism |
| **Composition/layout** ⭐ | poster hierarchy + negative space | modular grid · asymmetric · strong negative space · diagonal dynamic · foreground–midground–background depth · hero headline + subhead hierarchy · full-bleed · radial · stacked bands · off-center focal |
| **Color palette** ⭐ | cleanest theme distinguisher (stops muddy gradients) | limited 2–3 color · duotone · monochrome + 1 accent · **riso fluorescent-pink + federal-blue** · Bauhaus primaries (red/yellow/blue) · '70s mustard/rust/avocado · '60s pop (hot-pink/orange) · teal-&-orange · CMYK process · cream/kraft base · neon-on-black · named hex (e.g. `#0047AB`) |
| **Typography treatment** ⭐ | headline LOOK (we only passed the words) | **put exact words in "quotes"** + name a REAL type style: bold condensed grotesque (Helvetica/Akzidenz) · geometric sans (Futura/Bauhaus) · slab serif · '70s display serif · wood-type · hand-lettered · **ransom-note cut-out letters** · stencil · all-caps · knockout/reversed · huge headline + small caption |
| **Print finish / texture** | "made by hand, not AI-slick" | halftone dots · **Ben-Day dots** · riso ink misregistration/overprint · letterpress deboss · newsprint · kraft/cardstock · aged/foxed paper · fold creases · coffee stains · deckled vs scissor-cut edges |
| **Lighting / capture** | keeps it "scanned" not "rendered" (anti-3D) | flat even studio light · shadowless scanned-document light · straight-on/head-on · flat-lay top-down · subtle paper drop-shadows |
| **Mood** | tone anchor | playful · bold · urgent · editorial/serious · nostalgic · optimistic · ominous · satirical · activist/protest |

**One-line image structure** (consensus of Nano-Banana/Ideogram/OpenAI/Flux — Ideogram is
"format-first", best for baked text):
`[MEDIUM] + [ART MOVEMENT/ERA] of [SUBJECT + SCENE], [COMPOSITION/hierarchy/negative space],
[straight-on scanned-flat framing] + [flat even light, paper drop-shadows], [named limited COLOR
PALETTE], [PRINT FINISH/texture], headline "EXACT WORDS" in [NAMED TYPE STYLE] [placement], [MOOD],
[aspect]` — then per model: Omni/Nano-Banana/Flux/DALL·E take **no negatives** (phrase positively);
SDXL needs a negative field; Midjourney uses `--no` + params last.
Sources: Nano-Banana https://deepmind.google/models/gemini-image/prompt-guide/ · Ideogram
https://docs.ideogram.ai/using-ideogram/prompting-guide/2-prompting-fundamentals · OpenAI
https://developers.openai.com/cookbook/examples/multimodal/image-gen-models-prompting-guide · Flux
https://docs.bfl.ml/guides/prompting_summary · Midjourney https://docs.midjourney.com/hc/en-us/articles/32859204029709-Parameter-List

---

## 2. Video prompt

Removed in this fork. Upstream sent each poster to an image-to-video model with a motion
prompt; here every frame is drawn in code, so there is no motion prompt to write. Per-shot
motion is set with `camera_move` and `stamp` in beats.json (see `beat-layer.md` and
`local-engine.md`).

---

## 3. Layering

The code engine moves the pieces Apple Vision can find in the poster. Distinct cut-outs with
visible edges, shadows and some flat background between them come out as separate pieces and
each one gets its own entrance. A blended scene, or pieces that all overlap, comes out as one
mass: it can only land as a whole. So push the *layering* in the image prompt (section 1):
"3 to 5 distinct cut-out pieces with some of the flat background visible between them"
(`keyframes.py` adds this line).

---

## 4. Real people

The code engine has no content filter, so real people and logos animate like anything else.
Whether to depict a real person is a separate decision for the owner; generic, invented
figures are the default.

---

## 4b. C-roll anchor locks (photo → poster, validated 2026-07-17)

C-roll's whole trick is one photographic sticker that never gets redrawn while the paper
world is generated around it. Three lock templates, each earned by a failed generation
(`croll_keyframes.py` bakes them in — reproduced here for hand-run prompts):

**FACE LOCK (portrait).** "Her/his face and hair from the attached photo are cut out as a
PHOTOGRAPHIC sticker with a torn white paper border — keep the facial identity, features and
the exact expression from the photo pixel-faithful; do not redraw, repaint or stylize the
face; NO halftone dots, print texture or ink treatment on the face or hair. All poses and
gestures are expressed by the body only. From the neck down the body is a hand-drawn
paper-doll illustration jointed like a vintage paper puppet, FULLY CLOTHED in {outfit}."
- *Poses go to the body only*: asking the model for a wink or a smile redraws the face.
- *Scope halftone to the background* or the print dots bleed onto skin.
- *Lock the clothing* or the paper-doll body drifts (one run produced a bare mannequin).

**PRODUCT LOCK.** "{The product} from the attached photo is cut out as a PHOTOGRAPHIC
sticker with a clean scissor-cut edge and a soft real paper drop shadow — keep its exact
shape, materials, surface reflections and every word of its label typography pixel-faithful.
Do not redraw, restyle or repaint the subject or its label. Re-style ONLY the world around
it as printed paper collage."

The code engine never redraws a poster, so the face or label stays exactly as the image
model made it. Check the poster itself for a redrawn face or a re-lettered label.

---

## 5. Theme presets — combine the dimensions

A **theme preset** = one pick from each image dimension (§1) + a motion preset (§2), on top of
the common Vox constraints. This is how we offer "different theme options" without
hand-writing each prompt. The library (`styles.THEME_PRESETS`):

| Preset | Era/movement | Palette | Type style | Print finish | Motion preset | Fits topics |
|---|---|---|---|---|---|---|
| `american-retro` | 1950s US ad/pulp | bold retro primaries | wood-type / bold slab | halftone, aged | punchy | ads, sports, business, money |
| `swiss-modern` | Swiss/Intl Typographic | 2-color + red accent | Helvetica/Akzidenz grotesk | clean flat, subtle grain | calm | tech, finance, explainers |
| `punk-zine` | 90s punk/DIY | B&W + 1 spot color | ransom-note cut letters | photocopy, misregistration | punchy/max | rebellion, music, counterculture |
| `soviet-constructivist` | Russian Constructivism | red/black/cream | bold condensed diagonal | letterpress, newsprint | punchy | politics, revolution, industry |
| `wpa-propaganda` | 1930s WPA poster | muted 3-color | stencil / gothic | screenprint grain | calm | history, labor, public health |
| `70s-groovy` | 1970s | mustard/rust/avocado | bulbous display serif | riso grain | punchy | culture, food, nostalgia |
| `chinese-ink` | Chinese woodblock/ink | ink + vermilion | Chinese brush + red seal | rice-paper, seal | calm/punchy | Chinese history/culture |
| `atomic-age` | 1950s futurism | teal/orange/cream | atomic script | halftone | punchy | science, space, future |
| `newsprint-editorial` | mid-century front-page news feature | cream/deep red/mustard/charcoal | bold condensed newsprint headline | aged paper, heavy halftone | punchy | news, AI/tech explainers, editorial features |
| `gilded-deco` | 1920s art-deco luxury advertisement | aged cream/champagne gold/charcoal | elegant didone serif, wide tracking | gold foil, fine halftone | calm | luxury goods, perfume, watches, heritage brands |

**How to use:** the agent reads the topic → suggests 3–4 fitting presets (or composes a new one
by mixing the banks in §1–§2) → `style_bakeoff.py` renders one beat in each → the user picks. The
picked preset's fields drop into the image prompt (via `collage_style` + palette/type/finish) and
its `motion_style` into the video prompt. The common Vox constraints and stability anchors are
always on.
