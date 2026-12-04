#!/usr/bin/env python3
"""
Assembly stage (ffmpeg): shot clips + the one narration track (+ optional music) -> final.mp4

Timeline: beats are laid end to end using the spans audio.py measured on the real
narration, and each shot fills its share of its beat, so picture and voice stay
locked. The narration is one continuous file (natural pauses kept). Captions are
per BEAT, rendered as Pillow PNGs and composited with `overlay` (works on an
ffmpeg build without libass or drawtext). No watermark.

Music is never generated. "music_path" (a local, licensed file) is optional; when
set it is ducked under the voice. "mix": {"music": 0.35, "voice": 1.0}.

Usage: python3 assemble.py <project_dir>
"""
import json
import os
import subprocess
import sys

import text_overlay

FPS = 24
RES = {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080),
       "3:4": (1080, 1440), "4:3": (1440, 1080)}


def ff(args):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def shots_of(beat):
    if beat.get("shots"):
        yield from beat["shots"]
    else:
        yield beat


def run(project_dir):
    with open(os.path.join(project_dir, "beats.json")) as f:
        doc = json.load(f)
    if not doc.get("narration_full"):
        sys.exit("run audio.py first")
    beats = doc["beats"]
    W, H = RES.get(doc.get("aspect", "16:9"), (1920, 1080))
    fps = int(doc.get("fps", FPS))
    mix = doc.get("mix", {})
    music_vol = float(mix.get("music", 0.35))
    voice_vol = float(mix.get("voice", 1.0))
    cap_style = doc.get("caption_style", "white")
    tmp = os.path.join(project_dir, "_seg")
    os.makedirs(tmp, exist_ok=True)
    total = float(doc.get("film_total") or beats[-1]["span_end"])

    # ---- 1) every shot normalised to the film frame, exact frame count ----
    seg_files = []
    for beat in beats:
        acc = beat["span_start"]
        for i, s in enumerate(shots_of(beat)):
            dur = float(s["dur"])
            f0, f1 = round(acc * fps), round((acc + dur) * fps)
            acc += dur
            clip = s.get("clip_path")
            if not clip or not os.path.exists(clip):
                sys.exit(f"beat {beat['id']} shot {s.get('id', i)}: no clip_path (run local_clips.py)")
            out = os.path.join(tmp, f"seg_{len(seg_files):02d}.mp4")
            fc = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                  f"setsar=1,fps={fps},tpad=stop_mode=clone:stop_duration=2[v]")
            ff(["-i", clip, "-an", "-filter_complex", fc, "-map", "[v]",
                "-frames:v", str(f1 - f0), "-c:v", "libx264", "-crf", "18",
                "-pix_fmt", "yuv420p", out])
            seg_files.append(out)

    listf = os.path.join(tmp, "list.txt")
    with open(listf, "w") as f:
        for s in seg_files:
            f.write(f"file '{os.path.abspath(s)}'\n")
    body = os.path.join(tmp, "body_silent.mp4")
    ff(["-f", "concat", "-safe", "0", "-i", listf, "-c", "copy", body])

    # ---- 2) captions, one PNG per beat ----
    cap_pngs = []
    if doc.get("captions", True):
        for beat in beats:
            p = os.path.join(tmp, f"cap_{beat['id']}.png")
            acc_col = None
            if cap_style == "paper":
                kf = next((s["keyframe_path"] for s in shots_of(beat)
                           if s.get("keyframe_path") and os.path.exists(s["keyframe_path"])), None)
                acc_col = text_overlay.accent_color(kf) if kf else None
            text_overlay.render_caption(beat["narration"], p, W, H, accent=acc_col, style=cap_style)
            cap_pngs.append((p, beat))

    # ---- 3) one pass: captions over the picture, narration (+ ducked music) ----
    inputs = ["-i", body]
    for p, _ in cap_pngs:
        inputs += ["-i", p]
    narr_idx = len(cap_pngs) + 1
    inputs += ["-i", doc["narration_full"]]
    music = doc.get("music_path")
    if music and not os.path.exists(music):
        sys.exit(f"music_path not found: {music}")

    chain, prev = [], "[0:v]"
    for i, (_, beat) in enumerate(cap_pngs):
        s0 = beat.get("speech", [beat["span_start"]])[0]
        s, e = max(beat["span_start"], s0 - 0.1), beat["span_end"] - 0.04
        lbl = f"[v{i + 1}]"
        chain.append(f"{prev}[{i + 1}:v]overlay=0:0:enable='between(t,{s:.3f},{e:.3f})'{lbl}")
        prev = lbl
    chain.append(f"{prev}null[v]")
    # loudness: -16 LUFS integrated, -1.5 dBTP peak (a web/YouTube-style level)
    chain.append(f"[{narr_idx}:a]loudnorm=I=-16:TP=-1.5:LRA=11,volume={voice_vol},"
                 f"aresample=44100,apad,atrim=0:{total:.3f}[narr]")
    if music:
        inputs += ["-i", music]
        chain.append("[narr]asplit=2[nA][nB]")
        chain.append(f"[{narr_idx + 1}:a]atrim=0:{total:.3f},volume={music_vol},"
                     f"afade=t=out:st={max(total - 2, 0):.2f}:d=2[bg]")
        chain.append("[bg][nA]sidechaincompress=threshold=0.02:ratio=12:attack=5:release=350[bgd]")
        chain.append(f"[nB][bgd]amix=inputs=2:normalize=0:duration=longest,atrim=0:{total:.3f}[a]")
    else:
        chain.append("[narr]anull[a]")

    final = os.path.join(project_dir, "final.mp4")
    ff([*inputs, "-filter_complex", ";".join(chain), "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", final])
    print("FINAL:", final, f"({total:.2f} s, {len(seg_files)} shots, {fps} fps"
          f"{', music ' + os.path.basename(music) if music else ', no music'})")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python3 assemble.py <project_dir>")
    run(os.path.abspath(sys.argv[1]))
