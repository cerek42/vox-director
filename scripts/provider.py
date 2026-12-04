#!/usr/bin/env python3
"""
Provider abstraction: the pluggable image backend the pipeline stages talk to.

This fork generates IMAGES only. Nothing here calls a video model: all motion is
drawn in code by local_clips.py. Voice is ElevenLabs (audio.py), not a provider.

Backends:
  higgsfield_cli  (default) the logged-in `higgsfield` CLI, app credits.
                  Default model Nano Banana 2 (`nano_banana_flash`, 1.5 credits at 1k);
                  `nano_banana_2_lite` is 1 credit (1k only).

Spend guard: every paid job is priced first with the free `generate cost` call,
then booked to <project>/spend.jsonl. A job that would take the project past its
credit cap is refused before anything is created. Cap: beats.json "credit_cap",
else env VOX_CREDIT_CAP, else DEFAULT_CAP. Set VOX_DRY_RUN=1 to price and
validate every request without creating any job.

Pick a backend per project with beats.json {"provider": "higgsfield_cli"}.
Adding a backend: subclass Provider and add one registry entry.
"""
import json
import os
import time
from abc import ABC, abstractmethod

import higgsfield_cli

DEFAULT_CAP = 20.0


class ProviderError(RuntimeError):
    pass


class Provider(ABC):
    """The surface the stages need. get_status normalizes every backend's polling
    response to {status: pending|completed|failed, output: <url|None>, error}."""
    name = "base"
    default_image_model = None
    default_edit_model = None
    resubmit_stalled = False     # a stalled job may still finish and bill; never double-submit
    resubmit_failed = True       # a failed job is resubmitted (each resubmit passes the cap check)

    @abstractmethod
    def submit_image(self, model, prompt, **params): ...
    @abstractmethod
    def get_status(self, job_id): ...
    @abstractmethod
    def upload(self, path): ...
    @abstractmethod
    def download(self, url, dest): ...

    def image_params(self, model, aspect="16:9", resolution="1k"):
        return {"aspect_ratio": aspect, "resolution": resolution}

    def image_refs(self, refs):
        """Params that attach reference images (upload ids) to an image job."""
        return {"image_references": list(refs)}


# Old upstream model ids still found in beats.json files -> Higgsfield job types.
MODEL_ALIASES = {
    "google/nano-banana-2/text-to-image": "nano_banana_flash",
    "google/nano-banana-2/edit": "nano_banana_flash",
    "nano_banana_2": "nano_banana_flash",
    "openai/gpt-image-2/text-to-image": "gpt_image_2",
    "openai/gpt-image-2/edit": "gpt_image_2",
}


class HiggsfieldCLIProvider(Provider):
    name = "higgsfield_cli"
    default_image_model = "nano_banana_flash"     # Nano Banana 2
    default_edit_model = "nano_banana_flash"      # same model, with image_references

    def __init__(self, project_dir=None, cap=None):
        self.project_dir = project_dir
        env_cap = os.environ.get("VOX_CREDIT_CAP")
        self.cap = float(cap if cap is not None else env_cap if env_cap else DEFAULT_CAP)
        self.dry = os.environ.get("VOX_DRY_RUN") == "1"
        self.ledger = os.path.join(project_dir, "spend.jsonl") if project_dir else None
        self._session_spent = 0.0
        self._dry_jobs = {}

    # ---- spend ledger -------------------------------------------------------------
    def spent(self):
        if not self.ledger or not os.path.exists(self.ledger):
            return self._session_spent
        total = 0.0
        with open(self.ledger) as f:
            for line in f:
                if line.strip():
                    total += float(json.loads(line).get("credits", 0))
        return total

    def _book(self, model, credits, job_id, note=""):
        self._session_spent += credits
        if not self.ledger:
            return
        os.makedirs(os.path.dirname(self.ledger), exist_ok=True)
        with open(self.ledger, "a") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "provider": self.name,
                                "model": model, "credits": credits, "job_id": job_id,
                                "note": note}) + "\n")

    # ---- surface --------------------------------------------------------------------
    @staticmethod
    def resolve_model(model):
        return MODEL_ALIASES.get(model, model)

    def image_params(self, model, aspect="16:9", resolution="1k"):
        model = self.resolve_model(model)
        if model == "nano_banana_2_lite":            # Lite is 1k only
            return {"aspect_ratio": aspect}
        return {"aspect_ratio": aspect, "resolution": resolution}

    def submit_image(self, model, prompt, **params):
        model = self.resolve_model(model)
        price = higgsfield_cli.cost(model, prompt, **params)   # free; validates params too
        already = self.spent()
        if already + price > self.cap + 1e-9:
            raise ProviderError(f"credit cap: {already:g} spent + {price:g} for this image > cap "
                                f"{self.cap:g}. Nothing was created. Raise credit_cap only with "
                                f"the owner's go.")
        if self.dry:
            jid = f"dry-{len(self._dry_jobs) + 1}"
            self._dry_jobs[jid] = price
            print(f"  [dry run] {model} would cost {price:g} credits (validated, not created)")
            return jid
        # book BEFORE creating: if the response cannot be read, the charge is still counted
        self._book(model, price, None, note=prompt[:60])
        try:
            jid = higgsfield_cli.create(model, prompt, **params)
        except higgsfield_cli.HiggsfieldError as e:
            raise ProviderError(f"create failed (its cost stays booked; check "
                                f"`higgsfield generate list --image`): {e}")
        self._book(model, 0.0, jid, note="job id for the booking above")
        print(f"  [higgsfield] {model} job {jid}: {price:g} credits "
              f"(project total {self.spent():g} of cap {self.cap:g})")
        return jid

    def get_status(self, job_id):
        if job_id.startswith("dry-"):
            return {"status": "completed", "output": None, "error": "dry run"}
        try:
            d = higgsfield_cli.get(job_id)
        except higgsfield_cli.HiggsfieldError as e:
            return {"status": "pending", "output": None, "error": str(e)}   # transient: keep polling
        st = str(d.get("status", "")).lower()
        if st in ("completed", "succeeded", "success", "done"):
            out = d.get("result_url") or d.get("url")
            if not out and isinstance(d.get("results"), list) and d["results"]:
                r0 = d["results"][0]
                out = r0.get("url") if isinstance(r0, dict) else r0
            return {"status": "completed", "output": out, "error": None}
        if st in ("failed", "error", "nsfw", "canceled", "cancelled", "rejected"):
            return {"status": "failed", "output": None, "error": json.dumps(d)[:300]}
        return {"status": "pending", "output": None, "error": None}

    def upload(self, path):
        if self.dry:
            return path          # the CLI accepts a local path as a media flag (auto-upload)
        return higgsfield_cli.upload(path)

    def download(self, url, dest):
        return higgsfield_cli.download(url, dest)

    def balance(self):
        return higgsfield_cli.balance()


_REGISTRY = {"higgsfield_cli": HiggsfieldCLIProvider}


def get_provider(name=None, project_dir=None, cap=None):
    """Return a Provider instance by name (default 'higgsfield_cli')."""
    name = (name or "higgsfield_cli").lower()
    if name not in _REGISTRY:
        raise ProviderError(f"unknown provider '{name}'; available: {list(_REGISTRY)}")
    return _REGISTRY[name](project_dir=project_dir, cap=cap)


def run_jobs(prov, specs, *, poll_s=3, stall_s=90, max_retries=1, deadline_s=900):
    """Submit + poll a batch of jobs.

    specs: dict of key -> submit() callable returning a job id. A FAILED job is
    resubmitted up to `max_retries` times when the backend allows it (each resubmit
    is a new paid job and passes the credit cap again). A job that is only slow is
    never resubmitted on a backend that bills it anyway (resubmit_stalled False).
    A submit refused by the cap marks that key None and the batch continues.
    Returns key -> output URL (or None).
    """
    st = {}
    for key, submit in specs.items():
        try:
            st[key] = {"pid": submit(), "t": time.time(), "tries": 0}
            print(f"[{key}] submitted {st[key]['pid']}")
        except ProviderError as e:
            print(f"[{key}] NOT submitted: {e}")
    done = {k: None for k in specs if k not in st}
    deadline = time.time() + deadline_s
    while len(done) < len(specs) and time.time() < deadline:
        time.sleep(0 if all(s["pid"].startswith("dry-") for s in st.values()) else poll_s)
        now = time.time()
        for key, submit in specs.items():
            if key in done:
                continue
            s = st[key]
            r = prov.get_status(s["pid"])
            status = r["status"]
            stalled = status == "pending" and now - s["t"] > stall_s
            if status == "completed":
                done[key] = r["output"]
                print(f"[{key}] done")
            elif (status == "failed" and prov.resubmit_failed) or (stalled and prov.resubmit_stalled):
                if s["tries"] < max_retries:
                    s["tries"] += 1
                    try:
                        s["pid"] = submit()
                    except ProviderError as e:
                        done[key] = None
                        print(f"[{key}] resubmit refused: {e}")
                        continue
                    s["t"] = time.time()
                    print(f"[{key}] {status} -> resubmit #{s['tries']} ({s['pid']})")
                elif status == "failed":
                    done[key] = None
                    print(f"[{key}] FAILED: {(r.get('error') or '')[:200]}")
            elif status == "failed":
                done[key] = None
                print(f"[{key}] FAILED: {(r.get('error') or '')[:200]}")
    for key in specs:
        if key not in done:
            print(f"[{key}] still pending at the deadline (job {st[key]['pid']}); "
                  f"check it with `higgsfield generate get {st[key]['pid']}`")
            done[key] = None
    return done
