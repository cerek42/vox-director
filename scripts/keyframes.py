#!/usr/bin/env python3
"""
Keyframe stage: one styled keyframe per SHOT.

Each beat holds one or more shots (different framings of the same narration
beat) so the cut has variety. Falls back to one implicit shot per beat if a
beat has no "shots". A shot with "from": "<shot id>" reuses that sibling's
poster as a code crop (local_clips.py), so it costs nothing here. Generates
concurrently through the provider (default: Higgsfield CLI, Nano Banana 2),
downloads to <project>/keyframes/kf_<beat><shot>.png, records url+path onto each
shot. Every paid image is priced first and checked against "credit_cap".

Usage: python3 keyframes.py <project_dir>
       VOX_DRY_RUN=1 python3 keyframes.py <project_dir>   (price + validate, create nothing)
"""
import json
import os
import sys

from provider import get_provider, run_jobs
from styles import compose_keyframe_prompt, compose_collage_prompt, resolve_theme

# The local engine animates the cut-out pieces it can find (Apple Vision), so a
# poster whose pieces sit apart on the flat background moves better.
LOCAL_ENGINE_HINT = (" Compose it as 3 to 5 distinct cut-out pieces with some of the flat "
                     "background visible between them; keep the headline banner its own piece.")
# Burned-in captions sit in the bottom fifth; a headline there collides with them.
CAPTION_BAND_HINT = (" Place the headline banner in the upper half of the frame and keep the "
                     "bottom fifth free of any text.")


def shots_of(beat):
    """Yield (shot_dict, shot_key) for a beat; synthesize one shot if none."""
    if beat.get("shots"):
        for s in beat["shots"]:
            yield s, f"{beat['id']}{s.get('id','')}"
    else:
        yield beat, f"{beat['id']}"   # beat acts as its own single shot


def run(project_dir):
    bpath = os.path.join(project_dir, "beats.json")
    with open(bpath) as f:
        doc = json.load(f)
    aspect = doc.get("aspect", "16:9")
    prov = get_provider(doc.get("provider"), project_dir, doc.get("credit_cap"),
                        usd_cap=doc.get("usd_cap"), video=doc.get("video"))
    img_model = doc.get("image_model") or prov.default_image_model   # provider id, or "default" / "cheap"
    img_res = doc.get("image_resolution", "1k")       # 1k (default) | 2k | 4k
    style = doc.get("style", "painterly")
    theme = resolve_theme(doc.get("theme")) or {}   # theme preset -> full look bundle
    collage_style = theme.get("idiom") or doc.get("collage_style", "american-retro")
    # a registered theme wins; a custom (unregistered) theme may set these at doc level
    t_palette = theme.get("palette") or doc.get("palette")
    t_type = theme.get("type_style") or doc.get("type_style")
    t_finish = theme.get("finish") or doc.get("finish")
    era = doc.get("era")            # only needed for the painterly (per-dynasty) style
    kf_dir = os.path.join(project_dir, "keyframes")
    os.makedirs(kf_dir, exist_ok=True)

    specs, by_key = {}, {}
    for beat in doc["beats"]:
        for shot, key in shots_of(beat):
            if shot.get("from"):                # a code crop of a sibling poster: free
                continue
            if shot.get("keyframe_path") and os.path.exists(shot["keyframe_path"]):
                continue                        # already generated or hand-made: never pay twice
            scene = shot["scene"]
            if style == "collage":
                prompt = compose_collage_prompt(scene, beat.get("title_cn", ""), beat.get("title_en", ""),
                                                beat.get("bg", "warm ochre"), aspect,
                                                with_title=shot.get("title", True),
                                                style=collage_style, palette=t_palette,
                                                type_style=t_type, finish=t_finish)
            else:
                prompt = compose_keyframe_prompt(era, scene, beat.get("title_cn", ""),
                                                 beat.get("title_en", ""), aspect)
            if doc.get("engine", "local") == "local":
                prompt += LOCAL_ENGINE_HINT
            if doc.get("captions", True) and shot.get("title", True):
                prompt += CAPTION_BAND_HINT
            shot["keyframe_prompt"] = prompt
            specs[key] = (lambda p=prompt: prov.submit_image(img_model, p,
                                                             **prov.image_params(img_model, aspect, img_res)))
            by_key[key] = shot

    done = run_jobs(prov, specs, poll_s=4, stall_s=120, max_retries=1, deadline_s=600)

    for key, url in done.items():
        if not url:
            continue
        ext = os.path.splitext(url.split("?")[0])[1] or ".png"
        dest = os.path.join(kf_dir, f"kf_{key}{ext}")
        prov.download(url, dest)
        shot = by_key[key]
        shot["keyframe_url"] = url
        shot["keyframe_path"] = dest
        print(f"[{key}] saved {dest}")

    with open(bpath, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print("updated", bpath)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python3 keyframes.py <project_dir>")
    run(os.path.abspath(sys.argv[1]))
