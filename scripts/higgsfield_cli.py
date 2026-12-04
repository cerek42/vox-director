#!/usr/bin/env python3
"""
Higgsfield CLI client for vox-director (image generation only).

Wraps the `higgsfield` command line tool, which must already be installed and
logged in (`higgsfield auth login`). The CLI bills the account's app credits.

    cost(job_type, prompt, **params)    -> credits for this exact request (free, validates params)
    create(job_type, prompt, **params)  -> job id (PAID)
    get(job_id)                         -> {"status", "result_url", ...}
    upload(path)                        -> upload id (usable as an image reference)
    balance()                           -> available credits (number only)

Params are passed as `--name value`; a list value becomes a repeated flag (for
example image_references=[id1, id2]). Run `higgsfield model get <job_type>` to
see what a model accepts. Unknown params and bad values are refused by the CLI
itself (exit code 4), and `cost` does that check without spending.
"""
import json
import os
import shutil
import subprocess

CLI = os.environ.get("HIGGSFIELD_CLI", "higgsfield")


class HiggsfieldError(RuntimeError):
    pass


def _bin():
    path = shutil.which(CLI)
    if not path:
        raise HiggsfieldError(f"'{CLI}' not found on PATH; install the Higgsfield CLI and run "
                              "`higgsfield auth login`")
    return path


def _flags(params):
    out = []
    for k, v in params.items():
        if v is None:
            continue
        vals = v if isinstance(v, (list, tuple)) else [v]
        for one in vals:
            if isinstance(one, bool):
                one = "true" if one else "false"
            out += [f"--{k}", str(one)]
    return out


def _run(args, timeout=300):
    r = subprocess.run([_bin(), *args, "--json", "--no-color"], capture_output=True,
                       text=True, timeout=timeout)
    if r.returncode != 0:
        msg = (r.stderr or r.stdout).strip()
        raise HiggsfieldError(f"higgsfield {args[0]} {args[1] if len(args) > 1 else ''} "
                              f"failed (exit {r.returncode}): {msg[:400]}")
    out = r.stdout.strip()
    try:
        return json.loads(out)
    except ValueError:
        raise HiggsfieldError(f"higgsfield returned non-JSON output: {out[:300]}")


def cost(job_type, prompt=None, **params):
    """Credits this request would cost. Free; the CLI also validates every param."""
    args = ["generate", "cost", job_type]
    if prompt is not None:
        args += ["--prompt", prompt]
    d = _run(args + _flags(params))
    return float(d["credits"])


def _find_id(d):
    """Pull the job id out of a create response. Observed 2026-12-04: a JSON list of
    id strings, e.g. ["f3bd21cf-..."]; dict shapes are handled too."""
    if isinstance(d, str) and len(d) >= 8:          # create returns ["<job id>"]
        return d
    if isinstance(d, list):
        for item in d:
            jid = _find_id(item)
            if jid:
                return jid
        return None
    if isinstance(d, dict):
        for k in ("id", "job_id"):
            if isinstance(d.get(k), str):
                return d[k]
        for k in ("job", "jobs", "data", "result", "results"):
            if k in d:
                jid = _find_id(d[k])
                if jid:
                    return jid
    return None


def create(job_type, prompt=None, **params):
    """Create one generation job and return its id. PAID: callers check the cap first."""
    args = ["generate", "create", job_type]
    if prompt is not None:
        args += ["--prompt", prompt]
    d = _run(args + _flags(params))
    jid = _find_id(d)
    if not jid:
        raise HiggsfieldError(f"create returned no job id: {json.dumps(d)[:300]}")
    return jid


def get(job_id):
    """One job's record: status, result_url (when done), and the rest of the CLI's JSON."""
    d = _run(["generate", "get", job_id])
    if isinstance(d, list):
        d = d[0] if d else {}
    return d


def upload(path):
    """Upload a local file; return its upload id (pass it as image_references)."""
    d = _run(["upload", "create", path])
    jid = _find_id(d)
    if not jid:
        raise HiggsfieldError(f"upload returned no id: {json.dumps(d)[:300]}")
    return jid


def balance():
    """Available credits on the signed-in account (only the number is returned)."""
    return float(_run(["account", "status"])["credits"])


def download(url, dest):
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", dest, url], check=True)
    if not os.path.exists(dest) or os.path.getsize(dest) == 0:
        raise HiggsfieldError(f"download produced an empty file: {url}")
    return dest
