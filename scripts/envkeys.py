#!/usr/bin/env python3
"""
Read an API key at runtime without ever printing or copying it.

Lookup order: the process environment, then the file named by VOX_ENV_FILE,
then a `.env` at the repo root. Lines look like NAME=value (quotes allowed).
"""
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_key(name):
    v = os.environ.get(name)
    if v:
        return v
    for path in (os.environ.get("VOX_ENV_FILE"), os.path.join(REPO, ".env")):
        if path and os.path.exists(path):
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("export "):
                        line = line[7:]
                    if line.startswith(name + "="):
                        val = line.split("=", 1)[1].strip().strip('"').strip("'")
                        if val:
                            return val
    raise SystemExit(f"{name} is not set (environment, VOX_ENV_FILE or repo .env)")
