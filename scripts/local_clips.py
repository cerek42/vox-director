#!/usr/bin/env python3
"""
Clip stage, local engine: every frame is drawn in code. No video model.

Run it AFTER audio.py: shot durations and word times come from the real narration.

For each shot:
  1. The keyframe poster is cover-fitted to the film frame (or a detail crop of
     another shot's poster: "from": "a", "crop": [x0, y0, x1, y1] as fractions,
     or "crop": "auto" for a 1.6x punch-in on the biggest cut-out).
  2. Apple Vision cuts the poster into its foreground pieces (scripts/cutout.py,
     free and local). An instance over 45% of the frame (Vision sometimes returns
     the whole collage as one) is split into its connected parts. Up to `max_pieces`
     pieces between 0.8% and 45% of the frame are kept. If none are left but the
     collage is one solid mass (up to 80% of the frame), that mass lands as one piece. Their spots on the backdrop are blurred (no ghost copy), and each
     piece arrives in code (pop, slap, fly-in, drop) and lands exactly where it was,
     so the assembled frame is the original poster.
  3. Arrivals are spread through the shot (the first right after the cut) and snap
     to the narration's word onsets, so something new appears every second or two.
  4. An optional code-drawn label ("stamp": "2% A YEAR") slaps in: numbers and key
     words stay crisp because no model renders them.
  5. A code camera: camera_move static | push_in | pull_out | pan | tilt | parallax,
     plus a small impact shake on each arrival.
  6. Frames are drawn with Pillow and piped to ffmpeg.

Per-shot fields (all optional): camera_move, stamp, stamp_pos [x, y] fractions,
from, crop, pieces (false to skip cut-outs), confetti (true). Doc-level: fps (24),
max_pieces (5).

Usage: python3 local_clips.py <project_dir> [only_keys] [--no-cutouts]
"""
import json
import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import cutout
from motion import Confetti, ease

FPS = 24
RES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080),
       "3:4": (1080, 1440), "4:3": (1440, 1080)}
STAMP_FONTS = ["/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf",
               "/System/Library/Fonts/Supplemental/Impact.ttf",
               "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
MIN_AREA, MAX_AREA = 0.008, 0.45
BLUR = 12               # placeholder blur radius: soft focus, not a smudge
WHOLE_MAX = 0.8          # a single solid collage up to this size still lands as one piece
ENTRANCES = ["pop", "slap", "fly", "pop", "drop", "slap"]


def shots_of(beat):
    if beat.get("shots"):
        for s in beat["shots"]:
            yield s, f"{beat['id']}{s.get('id', '')}"
    else:
        yield beat, f"{beat['id']}"


def cover_fit(img, W, H):
    img = img.convert("RGB")
    s = max(W / img.width, H / img.height)
    im = img.resize((max(W, round(img.width * s)), max(H, round(img.height * s))), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


# ------------------------------------------------------------------ pieces
def _components(mask_small):
    """4-connected components of a boolean array -> list of index arrays (pure numpy + BFS)."""
    from collections import deque
    h, w = mask_small.shape
    seen = np.zeros_like(mask_small, dtype=bool)
    comps = []
    for y0, x0 in zip(*np.nonzero(mask_small)):
        if seen[y0, x0]:
            continue
        q, pts = deque([(y0, x0)]), []
        seen[y0, x0] = True
        while q:
            y, x = q.popleft()
            pts.append((y, x))
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < h and 0 <= xx < w and mask_small[yy, xx] and not seen[yy, xx]:
                    seen[yy, xx] = True
                    q.append((yy, xx))
        comps.append(np.array(pts))
    return comps


def split_instance(im, W, H, out_prefix, erode_px=12):
    """Vision sometimes returns a whole collage as ONE instance. Erode its mask to break
    the thin bridges between paper pieces, then keep each connected part as its own
    piece (grown back and clipped to the original mask). Returns full-frame RGBA paths."""
    sc = 4
    alpha = im.split()[3]
    small = alpha.resize((W // sc, H // sc), Image.BILINEAR).point(lambda v: 255 if v > 128 else 0)
    small = small.filter(ImageFilter.MinFilter(2 * (erode_px // sc) + 1))
    parts = []
    for n, comp in enumerate(_components(np.asarray(small) > 0)):
        if len(comp) * sc * sc / (W * H) < MIN_AREA:
            continue
        m = np.zeros((H // sc, W // sc), dtype=np.uint8)
        m[comp[:, 0], comp[:, 1]] = 255
        grown = Image.fromarray(m, "L").filter(ImageFilter.MaxFilter(2 * (erode_px // sc) + 3))
        grown = grown.resize((W, H), Image.NEAREST)
        a = Image.fromarray(np.minimum(np.asarray(grown), np.asarray(alpha)), "L")
        piece = im.copy()
        piece.putalpha(a)
        path = f"{out_prefix}_part{n}.png"
        piece.save(path)
        parts.append(path)
    return parts


def find_pieces(canvas_path, work, W, H, max_pieces):
    """Vision instances -> [{img, mask, cx, cy, area}] cropped to their bbox, biggest first.
    An instance bigger than MAX_AREA is split into its connected parts first."""
    meta = os.path.join(work, "pieces.json")
    if os.path.exists(meta):
        with open(meta) as f:
            cached = json.load(f)
        if cached.get("canvas_mtime") == os.path.getmtime(canvas_path):
            return cached["pieces"]
    try:
        files = cutout.instances(canvas_path, os.path.join(work, "inst"))
    except cutout.CutoutError as e:
        print(f"  cut-out skipped: {e}")
        files = []

    def area_of(im):
        return im.split()[3].point(lambda v: 1 if v > 128 else 0).histogram()[1] / (W * H)

    cands, whole = [], []
    for f in files:
        im = Image.open(f).convert("RGBA")
        ar = area_of(im)
        if ar > MAX_AREA:
            parts = split_instance(im, W, H, os.path.splitext(f)[0])
            cands += parts
            if ar <= WHOLE_MAX:
                whole.append(f)
        else:
            cands.append(f)
    pieces = []

    def keep(i, f, im, area, big=False):
        pad = 6
        bb = im.split()[3].getbbox()
        bb = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(W, bb[2] + pad), min(H, bb[3] + pad))
        p = os.path.join(work, f"piece_{i}.png")
        im.crop(bb).save(p)
        pieces.append({"img": p, "mask": f, "cx": (bb[0] + bb[2]) / 2, "cy": (bb[1] + bb[3]) / 2,
                       "area": round(area, 4), "big": big})

    for i, f in enumerate(cands):
        im = Image.open(f).convert("RGBA")
        bb = im.split()[3].getbbox()
        if not bb:
            continue
        area = area_of(im)
        if not (MIN_AREA <= area <= MAX_AREA):
            continue
        keep(i, f, im, area)
    if not pieces and whole:
        # the collage is one solid paper mass: let the whole of it land on the table
        im = Image.open(whole[0]).convert("RGBA")
        keep(99, whole[0], im, area_of(im), big=True)
    pieces.sort(key=lambda d: -d["area"])
    pieces = pieces[:max_pieces]
    with open(meta, "w") as f:
        json.dump({"canvas_mtime": os.path.getmtime(canvas_path), "pieces": pieces}, f, indent=1)
    return pieces


def blur_spots(canvas, pieces):
    """Backdrop: the poster with each piece's spot blurred, so no sharp copy shows
    before the piece lands (colour and light are kept, so no patch)."""
    if not pieces:
        return canvas.copy()
    acc = np.zeros((canvas.height, canvas.width), dtype=np.uint8)
    for p in pieces:
        acc = np.maximum(acc, np.asarray(Image.open(p["mask"]).split()[3]))
    mask = Image.fromarray(acc, "L").filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(6))
    return Image.composite(canvas.filter(ImageFilter.GaussianBlur(BLUR)), canvas, mask)


class Piece:
    """A cut-out with a keyframe track. key = (t, x, y, s, r, a, easing). Shadow cached."""
    def __init__(self, img, keys, sway=0.35):
        self.im = img if isinstance(img, Image.Image) else Image.open(img).convert("RGBA")
        sh = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 120), (0, 0), self.im.split()[3])
        pad = 24
        big = Image.new("RGBA", (sh.width + 2 * pad, sh.height + 2 * pad), (0, 0, 0, 0))
        big.paste(sh, (pad, pad))
        self.shadow, self.pad = big.filter(ImageFilter.GaussianBlur(8)), pad
        self.keys = sorted(keys, key=lambda k: k[0])
        self.sway = sway
        self.phase = random.uniform(0, 6.28)

    def state(self, t):
        ks = self.keys
        if t <= ks[0][0]:
            return ks[0][1:6]
        if t >= ks[-1][0]:
            return ks[-1][1:6]
        for a, b in zip(ks, ks[1:]):
            if a[0] <= t <= b[0]:
                q = ease(b[6], (t - a[0]) / max(1e-6, b[0] - a[0]))
                return tuple(a[i] + (b[i] - a[i]) * q for i in range(1, 6))
        return ks[-1][1:6]

    def landed_at(self):
        return self.keys[-1][0]

    def draw(self, cv, t):
        x, y, s, r, a = self.state(t)
        if a <= 0.01 or s <= 0.01:
            return
        if t >= self.landed_at():
            r += self.sway * math.sin(t * 1.3 + self.phase)
        im, sh = self.im, self.shadow
        if abs(s - 1) > 1e-3:
            im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.BILINEAR)
            sh = sh.resize((max(1, round(sh.width * s)), max(1, round(sh.height * s))), Image.BILINEAR)
        if abs(r) > 0.05:
            im = im.rotate(r, expand=True, resample=Image.BICUBIC)
            sh = sh.rotate(r, expand=True, resample=Image.BICUBIC)
        if a < 0.999:
            im = im.copy()
            im.putalpha(im.split()[3].point(lambda v: int(v * a)))
        cv.alpha_composite(sh, (int(x - sh.width / 2 + 6), int(y - sh.height / 2 + 10)))
        cv.alpha_composite(im, (int(x - im.width / 2), int(y - im.height / 2)))


def entrance(kind, t0, x, y, W, H):
    """Keyframes for one arrival. Every entrance ends at scale 1, angle 0, in place.
    No overshoot easing on a piece: a scale dip below 1 or a position overshoot would show
    the blurred spot underneath. The impact shake gives the snap instead."""
    if kind == "slap":                    # from big, snaps down
        return [(t0, x, y, 1.45, -4, 0, "out"), (t0 + 0.04, x, y, 1.45, -4, 1, "out"),
                (t0 + 0.28, x, y, 1.0, 0, 1, "out")]
    if kind == "fly":                     # from the nearest side edge
        frm = -W * 0.35 if x < W / 2 else W * 1.35
        return [(t0, frm, y, 1.0, 10 if x > W / 2 else -10, 1, "out"),
                (t0 + 0.55, x, y, 1.0, 0, 1, "out")]
    if kind == "drop":
        return [(t0, x, -H * 0.4, 1.0, 0, 1, "linear"), (t0 + 0.6, x, y, 1.0, 0, 1, "bounce")]
    if kind == "settle":                  # a big paper mass dropped onto the table
        return [(t0, x, y, 1.07, 1.5, 0, "out"), (t0 + 0.05, x, y, 1.07, 1.5, 1, "out"),
                (t0 + 0.4, x, y, 1.0, 0, 1, "out")]
    # pop: appears larger and opaque in place, settles down to size (never below 1)
    return [(t0, x, y, 1.3, 5, 0, "out"), (t0 + 0.03, x, y, 1.3, 5, 1, "out"),
            (t0 + 0.4, x, y, 1.0, 0, 1, "out")]


# ------------------------------------------------------------------ stamp
def stamp_image(text, H, accent=(214, 64, 42)):
    """A torn cream-paper label with bold condensed ink text, drawn in code."""
    size = int(H * 0.085)
    fnt = None
    for p in STAMP_FONTS:
        if os.path.exists(p):
            fnt = ImageFont.truetype(p, size)
            break
    fnt = fnt or ImageFont.load_default()
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    l, t, r, b = d0.textbbox((0, 0), text, font=fnt)
    tw, th = r - l, b - t
    padx, pady = int(size * 0.45), int(size * 0.32)
    w, h = tw + 2 * padx, th + 2 * pady
    img = Image.new("RGBA", (w + 20, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rnd = random.Random(text)
    pts = []                               # jagged torn edge all round
    for i in range(0, w + 1, 14):
        pts.append((10 + i, 10 + rnd.uniform(-4, 4)))
    for i in range(0, h + 1, 14):
        pts.append((10 + w + rnd.uniform(-4, 4), 10 + i))
    for i in range(w, -1, -14):
        pts.append((10 + i, 10 + h + rnd.uniform(-4, 4)))
    for i in range(h, -1, -14):
        pts.append((10 + rnd.uniform(-4, 4), 10 + i))
    d.polygon(pts, fill=(246, 238, 220, 255))
    d.rectangle([10, 10, 10 + w, 10 + max(6, h // 10)], fill=tuple(accent[:3]) + (255,))
    d.text((10 + padx - l, 10 + pady - t + h // 20), text, font=fnt, fill=(28, 22, 18, 255))
    return img


# ------------------------------------------------------------------ camera
def camera(move, u, W, H):
    """u in 0..1 over the shot -> (zoom, dx, dy) for the frame crop."""
    e = ease("smooth", u)
    if move == "push_in":
        return 1.0 + 0.07 * e, 0, 0
    if move == "pull_out":
        return 1.07 - 0.07 * e, 0, 0
    if move == "pan":
        return 1.07, (-0.025 + 0.05 * e) * W, 0
    if move == "tilt":
        return 1.07, 0, (-0.025 + 0.05 * e) * H
    if move == "parallax":
        return 1.05, (0.012 - 0.024 * e) * W, 0
    return 1.0 + 0.015 * e, 0, 0           # static: a near-still hold


def shake(t, hits, amp=9.0):
    sx = sy = 0.0
    for h in hits:
        if t >= h:
            d = t - h
            k = amp * math.exp(-9 * d)
            sx += k * math.sin(d * 55)
            sy += k * math.cos(d * 47)
    return sx, sy


def schedule(n, dur, onsets, lead=0.12, snap=0.35):
    """n arrival times inside the shot. The first lands right after the cut, the rest
    are spread evenly to the end, so no stretch of the shot goes without something new
    arriving. Each time snaps to the nearest word onset within `snap` seconds."""
    if n == 0:
        return []
    if n == 1:
        targets = [lead if dur <= 2.6 else dur * 0.4]
    else:
        targets = [lead + (dur - lead) * i / n for i in range(n)]
    out = []
    for tt in targets:
        near = [o for o in onsets if abs(o - tt) <= snap and 0.05 <= o <= dur - 0.35]
        if near:
            tt = min(near, key=lambda o: abs(o - tt))
        if out and tt - out[-1] < 0.25:      # keep at least 0.25 s between arrivals
            tt = out[-1] + 0.25
        out.append(min(tt, dur - 0.3))
    return out


# ------------------------------------------------------------------ render
def render_shot(out, canvas, pieces, dur_frames, fps, move, onsets, stamp=None,
                stamp_pos=None, confetti=False, seed=0):
    random.seed(seed)
    W, H = canvas.size
    dur = dur_frames / fps
    backdrop = blur_spots(canvas, pieces).convert("RGBA")
    n_ev = len(pieces) + (1 if stamp else 0)
    times = schedule(n_ev, dur, onsets)
    layers = []
    for i, p in enumerate(pieces):
        kind = "settle" if p.get("big") else ENTRANCES[(i + seed) % len(ENTRANCES)]
        layers.append(Piece(p["img"], entrance(kind, times[i], p["cx"], p["cy"], W, H)))
    if stamp:
        sp = stamp_pos or [0.74, 0.18]
        st_img = stamp_image(stamp, H)
        st_img = st_img.rotate(-3 if seed % 2 else 3, expand=True, resample=Image.BICUBIC)
        sx, sy = sp[0] * W, sp[1] * H
        t0 = times[len(pieces)]
        layers.append(Piece(st_img, [(t0, sx, sy, 1.6, -6, 0, "out"), (t0 + 0.04, sx, sy, 1.6, -6, 1, "out"),
                                     (t0 + 0.3, sx, sy, 1.0, 0, 1, "back")], sway=0.2))
    hits = [L.landed_at() for L in layers]
    conf = Confetti(W, H, n=26, seed=seed) if confetti else None

    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(fps), "-i", "-", "-c:v", "libx264",
                          "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", out],
                         stdin=subprocess.PIPE)
    dt = 1.0 / fps
    for f in range(dur_frames):
        t = f * dt
        cv = backdrop.copy()
        for L in layers:
            L.draw(cv, t)
        if conf:
            conf.draw(cv, t, dt)
        z, dx, dy = camera(move, f / max(1, dur_frames - 1), W, H)
        sx, sy = shake(t, hits)
        cw, ch = W / z, H / z
        cx = min(max(W / 2 + dx + sx, cw / 2), W - cw / 2)
        cy = min(max(H / 2 + dy + sy, ch / 2), H - ch / 2)
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        frame = cv.convert("RGB").resize((W, H), Image.BILINEAR, box=box)
        p.stdin.write(frame.tobytes())
    p.stdin.close()
    p.wait()
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed on {out}")


def source_canvas(beat, shot, key, W, H, work):
    """The shot's frame-size poster: its own keyframe, or a crop of a sibling's."""
    src = shot
    if shot.get("from"):
        src = next(s for s in beat["shots"] if s.get("id") == shot["from"])
    path = src.get("keyframe_path")
    if not path or not os.path.exists(path):
        return None
    full = cover_fit(Image.open(path), W, H)
    crop = shot.get("crop")
    if crop == "auto":
        # punch in 1.6x on the biggest piece of the source poster
        base = os.path.join(work, "_src.png")
        full.save(base)
        pcs = find_pieces(base, os.path.join(work, "_src"), W, H, 1)
        cx, cy = (pcs[0]["cx"], pcs[0]["cy"]) if pcs else (W / 2, H / 2)
        cw, ch = W / 1.6, H / 1.6
        x0 = min(max(cx - cw / 2, 0), W - cw)
        y0 = min(max(cy - ch / 2, 0), H - ch)
        crop = [x0 / W, y0 / H, (x0 + cw) / W, (y0 + ch) / H]
    if crop:
        box = (crop[0] * W, crop[1] * H, crop[2] * W, crop[3] * H)
        full = full.resize((W, H), Image.LANCZOS, box=box)
    return full


def run(project_dir, only=None, cutouts=True):
    bpath = os.path.join(project_dir, "beats.json")
    with open(bpath) as f:
        doc = json.load(f)
    if not doc.get("narration_full"):
        sys.exit("run audio.py first: shot durations come from the narration")
    W, H = RES.get(doc.get("aspect", "16:9"), (1920, 1080))
    fps = int(doc.get("fps", FPS))
    max_pieces = int(doc.get("max_pieces", 5))
    clip_dir = os.path.join(project_dir, "clips")
    os.makedirs(clip_dir, exist_ok=True)

    n = 0
    for beat in doc["beats"]:
        for shot, key in shots_of(beat):
            n += 1
            if only and key not in only:
                continue
            work = os.path.join(project_dir, "layers", key)
            os.makedirs(work, exist_ok=True)
            canvas = source_canvas(beat, shot, key, W, H, work)
            if canvas is None:
                print(f"[{key}] no keyframe_path: run keyframes.py first")
                continue
            cpath = os.path.join(work, "canvas.png")
            canvas.save(cpath)
            use_pieces = cutouts and shot.get("pieces", True)
            pieces = find_pieces(cpath, work, W, H, max_pieces) if use_pieces else []
            # absolute frame bounds, so rounding never drifts against the audio
            t_abs = beat["span_start"] + float(shot.get("t0", 0))
            f0, f1 = round(t_abs * fps), round((t_abs + float(shot["dur"])) * fps)
            t0 = float(shot.get("t0", 0))
            onsets = [w - t0 for w in beat.get("word_times", [])]
            out = os.path.join(clip_dir, f"clip_{key}.mp4")
            move = shot.get("camera_move") or shot.get("motion") or "push_in"
            render_shot(out, canvas, pieces, f1 - f0, fps, move, onsets,
                        stamp=shot.get("stamp"), stamp_pos=shot.get("stamp_pos"),
                        confetti=bool(shot.get("confetti", doc.get("confetti", False))), seed=n)
            shot["clip_path"] = out
            shot["frames"] = f1 - f0
            shot["pieces_used"] = len(pieces)
            print(f"[{key}] {f1 - f0} frames ({(f1 - f0) / fps:.2f} s), {len(pieces)} pieces, "
                  f"camera {move}{', stamp ' + repr(shot['stamp']) if shot.get('stamp') else ''}")

    with open(bpath, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print("updated", bpath)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit("usage: python3 local_clips.py <project_dir> [only_keys] [--no-cutouts]")
    only = set(args[1].split(",")) if len(args) > 1 else None
    run(os.path.abspath(args[0]), only=only, cutouts="--no-cutouts" not in sys.argv)
