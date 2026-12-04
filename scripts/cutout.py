#!/usr/bin/env python3
"""
Local, free background removal (Apple Vision, macOS 14+). No API, no credits.

    instances(image_path, out_dir) -> list of RGBA PNG paths, one per foreground
                                      instance, each at full image size
    remove_bg(image_path, out_path) -> one RGBA PNG with every foreground instance

Compiles scripts/cutout.swift once into .cache/cutout (needs the Xcode command
line tools: `xcode-select --install`). On a dense, edge-to-edge poster Vision may
return the whole poster as one instance; callers filter by size.
"""
import json
import os
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "cutout.swift")
BIN = os.path.join(os.path.dirname(HERE), ".cache", "cutout")


class CutoutError(RuntimeError):
    pass


def _binary():
    if not os.path.exists(BIN) or os.path.getmtime(BIN) < os.path.getmtime(SRC):
        if not shutil.which("swiftc"):
            raise CutoutError("swiftc not found; run `xcode-select --install`")
        os.makedirs(os.path.dirname(BIN), exist_ok=True)
        subprocess.run(["swiftc", "-O", SRC, "-o", BIN], check=True)
    return BIN


def _run(image_path, out_dir, merged=False):
    args = [_binary(), image_path, out_dir] + (["--merged"] if merged else [])
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode == 3:
        return []
    if r.returncode != 0:
        raise CutoutError(f"cutout failed: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def instances(image_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    return _run(image_path, out_dir)


def remove_bg(image_path, out_path):
    tmp = out_path + ".d"
    files = _run(image_path, tmp, merged=True)
    if not files:
        raise CutoutError(f"no foreground found in {image_path}")
    shutil.move(files[0], out_path)
    shutil.rmtree(tmp, ignore_errors=True)
    return out_path


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        sys.exit("usage: python3 cutout.py <image> <out-dir> [--merged]")
    if "--merged" in sys.argv:
        print(remove_bg(sys.argv[1], os.path.join(sys.argv[2], "all.png")))
    else:
        print("\n".join(instances(sys.argv[1], sys.argv[2])))
