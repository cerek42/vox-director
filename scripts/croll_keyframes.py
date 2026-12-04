#!/usr/bin/env python3
"""
C-roll keyframe stage: anchor ONE still photo (a person or a product shot)
inside generated collage posters — "cutout roll".

Where A-roll re-styles a talking-head VIDEO (performance preserved) and B-roll
generates posters from TEXT alone, C-roll takes a single PHOTO: the subject is
cut out as a PHOTOGRAPHIC sticker (never redrawn) and the collage world is
generated around it per beat, via an image model with the photo as a reference
(Higgsfield Nano Banana 2 with image_references). The posters then animate
through local_clips.py like any other poster: the code engine never redraws
the photo, so the face or label stays exactly as generated.

THIS FORK: kept, untested. It was ported to the Higgsfield provider but no
credits were spent on it. Price it first with VOX_DRY_RUN=1.

Validated 2026-07-17 on two real productions (a product bottle; a portrait →
paper-doll explainer). Three hard-won prompt rules are baked in below:
  1. Poses/expressions must be expressed by the BODY only — asking the model
     to change the face (a wink, a smile) makes it redraw the face.
  2. Halftone/print texture bleeds onto the face unless you explicitly scope
     it to the background.
  3. For portraits, clothing must be locked too, or the paper-doll body drifts.
And one from the product run: label typography survives the edit. (Upstream also
wrote a FREEZE line for its video stage; this fork has no video stage.)

beats.json additions (see SKILL.md "C-roll mode"):
  "mode": "croll",
  "anchor_photo": "path/to/photo.png",       # local path or URL
  "croll_subject": "portrait" | "product",
  "subject_wardrobe": "her cream knitted sweater and charcoal trousers",  # portrait only
  "subject_desc": "the perfume bottle",       # product only (short noun phrase)

Usage: python3 croll_keyframes.py <project_dir>
"""
import json
import os
import sys

from provider import get_provider, run_jobs
from styles import compose_collage_prompt, resolve_theme

FACE_LOCK = (
    "The person's face and hair from the attached photo are cut out as a PHOTOGRAPHIC "
    "sticker with a torn white paper border — keep the facial identity, features and the "
    "exact expression from the photo pixel-faithful; do not redraw, repaint or stylize the "
    "face; NO halftone dots, print texture or ink treatment on the face or hair — the face "
    "stays a clean photographic print. All poses and gestures are expressed by the body "
    "only. From the neck down the body is a hand-drawn paper-doll illustration jointed "
    "like a vintage paper puppet with visible cut edges, FULLY CLOTHED in {wardrobe}. "
)

PRODUCT_LOCK = (
    "{subject} from the attached photo is cut out as a PHOTOGRAPHIC sticker with a clean "
    "scissor-cut edge and a soft real paper drop shadow — keep its exact shape, materials, "
    "surface reflections and every word of its label typography pixel-faithful. Do not "
    "redraw, restyle or repaint the subject or its label. Re-style ONLY the world around "
    "it as printed paper collage. "
)

# Appended to every C-roll poster prompt. Rules 2+3 from the validated runs.
CROLL_GUARDS = (
    " Halftone dots and print textures live on the BACKGROUND only. Newspaper scraps carry "
    "completely UNREADABLE blurred micro-text. No readable text anywhere in the image."
)

def build_lock(doc):
    kind = doc.get("croll_subject", "portrait")
    if kind == "product":
        return PRODUCT_LOCK.format(subject=doc.get("subject_desc", "The product")), kind
    wardrobe = doc.get("subject_wardrobe", "the same outfit as in the photo")
    return FACE_LOCK.format(wardrobe=wardrobe), kind


def shots_of(beat):
    if beat.get("shots"):
        for s in beat["shots"]:
            yield s, f"{beat['id']}{s.get('id','')}"
    else:
        yield beat, f"{beat['id']}"


def run(project_dir):
    bpath = os.path.join(project_dir, "beats.json")
    with open(bpath) as f:
        doc = json.load(f)
    photo = doc["anchor_photo"]
    if not os.path.isabs(photo) and not os.path.exists(photo):
        photo = os.path.join(project_dir, photo)       # relative to the project folder
    photo = os.path.abspath(photo)
    aspect = doc.get("aspect", "9:16")
    prov = get_provider(doc.get("provider"), project_dir, doc.get("credit_cap"),
                        usd_cap=doc.get("usd_cap"), video=doc.get("video"))
    img_model = doc.get("image_model") or prov.default_edit_model
    img_res = doc.get("image_resolution", "2k")
    theme = resolve_theme(doc.get("theme")) or {}
    collage_style = theme.get("idiom") or doc.get("collage_style", "newsprint-editorial")
    lock, kind = build_lock(doc)
    kf_dir = os.path.join(project_dir, "keyframes")
    os.makedirs(kf_dir, exist_ok=True)

    photo_ref = prov.upload(photo)                 # upload id, used as an image reference
    doc["anchor_photo_ref"] = photo_ref

    specs, by_key = {}, {}
    for beat in doc["beats"]:
        for shot, key in shots_of(beat):
            if shot.get("keyframe_path") and os.path.exists(shot["keyframe_path"]):
                continue
            world = compose_collage_prompt(shot["scene"], "", "",
                                           beat.get("bg", "flat cream paper"), aspect,
                                           with_title=False, style=collage_style,
                                           palette=theme.get("palette") or doc.get("palette"),
                                           type_style=theme.get("type_style") or doc.get("type_style"),
                                           finish=theme.get("finish") or doc.get("finish"))
            prompt = lock + world + CROLL_GUARDS
            shot["keyframe_prompt"] = prompt
            specs[key] = (lambda p=prompt: prov.submit_image(
                img_model, p, **prov.image_refs([photo_ref]),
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
        sys.exit("usage: python3 croll_keyframes.py <project_dir>")
    run(os.path.abspath(sys.argv[1]))
