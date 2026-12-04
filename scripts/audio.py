#!/usr/bin/env python3
"""
Audio stage: the whole narration in ONE ElevenLabs call, with word timestamps.

One call (not one per beat) keeps the voice's rhythm and pauses natural. The
character alignment ElevenLabs returns is turned into word timestamps
(audio/words.json) and into each beat's time span, so the visuals follow the
real audio, never the script.

  - voice: beats.json "voice" (defaults below: the "liam" ElevenLabs profile)
  - tempo: applied with ffmpeg atempo after synthesis; timestamps are scaled to match
  - beat spans: a beat runs from the middle of the pause before it to the middle of
    the pause after it, so laying the spans end to end reproduces the audio exactly
  - shot durations: each beat's span is shared among its shots in proportion to
    their planned "dur" (kept as "dur_plan")
  - no music is generated. Set "music_path" to a local, licensed track if you want one.

Spend guard: characters are counted before the call and refused above the cap
("voice_char_cap" in beats.json, else env VOX_VOICE_CHAR_CAP, else 1000). The
call is never retried automatically. If audio/voice-raw.json already holds the
same text, the API is not called again (free re-runs).

Key: ELEVENLABS_API_KEY (environment, VOX_ENV_FILE, or repo .env). Never printed.

Usage: python3 audio.py <project_dir> [--estimate] [--placeholder]
       --placeholder makes a free stand-in voice with macOS `say` (dry runs; never ships)
"""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

from envkeys import get_key

DEFAULT_VOICE = {            # ElevenLabs stock voice "Liam"; settings from Luka's approved profile
    "voice_id": "TX3LPaxmHKxFdv7VOQHJ",
    "model": "eleven_v4",
    "stability": 0.45,
    "similarity": 0.8,
    "style": 0.2,
    "tempo": 1.1,
}
DEFAULT_CHAR_CAP = 1000
END_HOLD = 0.8               # seconds of picture after the last word


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def full_text(doc):
    parts = [b["narration"].strip() for b in doc["beats"]]
    return " ".join(parts), parts


def synth(text, v, raw_mp3, raw_json):
    body = {"text": text, "model_id": v["model"],
            "voice_settings": {"stability": v["stability"], "similarity_boost": v["similarity"],
                               "style": v["style"], "use_speaker_boost": True}}
    url = (f"https://api.elevenlabs.io/v1/text-to-speech/{v['voice_id']}/with-timestamps"
           f"?output_format=mp3_44100_128")
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"xi-api-key": get_key("ELEVENLABS_API_KEY"),
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"ElevenLabs HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    with open(raw_mp3, "wb") as f:
        f.write(base64.b64decode(d["audio_base64"]))
    with open(raw_json, "w") as f:
        json.dump({"text": text, "voice": {k: v[k] for k in ("voice_id", "model")},
                   "alignment": d.get("alignment")}, f, ensure_ascii=False, indent=1)


def placeholder_voice(text, raw_mp3, raw_json):
    """Free stand-in: macOS `say`, with character times spread evenly over the audio."""
    aiff = raw_mp3 + ".aiff"
    subprocess.run(["say", "-r", "185", "-o", aiff, text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", aiff, "-ar", "44100", raw_mp3],
                   check=True)
    os.remove(aiff)
    dur = probe_dur(raw_mp3)
    step = dur / max(1, len(text))
    al = {"characters": list(text),
          "character_start_times_seconds": [i * step for i in range(len(text))],
          "character_end_times_seconds": [(i + 1) * step for i in range(len(text))]}
    with open(raw_json, "w") as f:
        json.dump({"text": text, "voice": {"voice_id": "placeholder", "model": "say"},
                   "alignment": al}, f, indent=1)


def words_from_alignment(al, scale):
    chars = al["characters"]
    st = al["character_start_times_seconds"]
    en = al["character_end_times_seconds"]
    words, cur = [], None
    for i, c in enumerate(chars):
        if c.isspace():
            if cur:
                words.append(cur)
                cur = None
            continue
        if cur is None:
            cur = {"text": "", "start": st[i] * scale, "end": en[i] * scale, "i0": i}
        cur["text"] += c
        cur["end"] = en[i] * scale
    if cur:
        words.append(cur)
    return words


def run(project_dir, estimate=False, placeholder=False):
    bpath = os.path.join(project_dir, "beats.json")
    with open(bpath) as f:
        doc = json.load(f)
    text, parts = full_text(doc)
    cap = int(doc.get("voice_char_cap") or os.environ.get("VOX_VOICE_CHAR_CAP") or DEFAULT_CHAR_CAP)
    v = {**DEFAULT_VOICE, **{k: x for k, x in doc.get("voice", {}).items() if k in DEFAULT_VOICE}}
    print(f"narration: {len(text)} characters (cap {cap}), voice {v['voice_id']} "
          f"model {v['model']} tempo {v['tempo']}")
    if "\u2014" in text:
        print("warning: the narration contains an em dash")
    if estimate:
        return

    adir = os.path.join(project_dir, "audio")
    os.makedirs(adir, exist_ok=True)
    raw_mp3, raw_json = os.path.join(adir, "voice-raw.mp3"), os.path.join(adir, "voice-raw.json")
    cached = None
    if os.path.exists(raw_json) and os.path.exists(raw_mp3):
        with open(raw_json) as f:
            cached = json.load(f)
    if placeholder:
        placeholder_voice(text, raw_mp3, raw_json)
        v["tempo"] = 1.0
        with open(raw_json) as f:
            cached = json.load(f)
        print("PLACEHOLDER voice (macOS say, even timing): for dry runs only")
    elif cached and cached.get("text") == text and cached.get("voice", {}).get("voice_id") == v["voice_id"]:
        print("reusing audio/voice-raw.mp3 (same text and voice; no API call)")
    else:
        if len(text) > cap:
            raise SystemExit(f"refused: {len(text)} characters is over the cap of {cap}")
        synth(text, v, raw_mp3, raw_json)
        print(f"ElevenLabs: {len(text)} characters synthesised")
        with open(raw_json) as f:
            cached = json.load(f)

    # tempo, then timestamps scaled to the tempo-adjusted audio
    tempo = float(v["tempo"])
    narr = os.path.join(adir, "narration.mp3")
    af = [] if abs(tempo - 1) < 1e-6 else ["-filter:a", f"atempo={tempo}"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw_mp3, *af, "-ar", "44100",
                    "-b:a", "192k", narr], check=True)
    total = probe_dur(narr)
    scale = 1.0 / tempo
    al = cached["alignment"]
    words = words_from_alignment(al, scale)
    with open(os.path.join(adir, "words.json"), "w") as f:
        json.dump([{k: (round(w[k], 3) if k != "text" else w[k]) for k in ("text", "start", "end")}
                   for w in words], f, ensure_ascii=False, indent=1)

    # beat spans: each beat owns its own words, in order (robust to any text normalisation
    # in the alignment, as long as the word count matches)
    counts = [len(p.split()) for p in parts]
    if sum(counts) != len(words):
        raise SystemExit(f"alignment has {len(words)} words, the script has {sum(counts)}; "
                         "check audio/voice-raw.json")
    owned, k = [], 0
    for n in counts:
        owned.append(words[k:k + n])
        k += n
    speech = [(ws[0]["start"], ws[-1]["end"]) for ws in owned]
    bounds = [0.0]
    for i in range(1, len(parts)):
        bounds.append((speech[i - 1][1] + speech[i][0]) / 2)
    end_hold = float(doc.get("end_hold", END_HOLD))
    bounds.append(max(total, speech[-1][1]) + end_hold)

    for i, beat in enumerate(doc["beats"]):
        s0, s1 = bounds[i], bounds[i + 1]
        beat["span_start"], beat["span_end"] = round(s0, 3), round(s1, 3)
        beat["narration_dur"] = round(s1 - s0, 3)
        beat["speech"] = [round(speech[i][0], 3), round(speech[i][1], 3)]
        beat["word_times"] = [round(w["start"] - s0, 3) for w in owned[i]]
        shots = beat.get("shots") or []
        if shots:
            plan = [float(s.get("dur_plan", s.get("dur", 1))) for s in shots]
            span = s1 - s0
            acc = 0.0
            for s, p in zip(shots, plan):
                s["dur_plan"] = p
                s["dur"] = round(span * p / sum(plan), 3)
                s["t0"] = round(acc, 3)          # shot start inside its beat
                acc += s["dur"]
        else:
            beat["dur"] = beat["narration_dur"]
        print(f"[beat {beat['id']}] {s0:6.2f} to {s1:6.2f}  ({s1 - s0:.2f} s, "
              f"{len(beat['word_times'])} words)")

    doc["narration_full"] = narr
    doc["narration_total"] = round(total, 3)
    doc["film_total"] = round(bounds[-1], 3)
    with open(bpath, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    print(f"narration {total:.2f} s; film {bounds[-1]:.2f} s with the end hold -> {narr}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python3 audio.py <project_dir> [--estimate] [--placeholder]")
    run(os.path.abspath(sys.argv[1]), estimate="--estimate" in sys.argv,
        placeholder="--placeholder" in sys.argv)
