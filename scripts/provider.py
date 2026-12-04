#!/usr/bin/env python3
"""
Provider abstraction: the pluggable image backend the pipeline stages talk to.

This fork generates IMAGES only. Nothing here calls a video model: all motion is
drawn in code by local_clips.py. Voice is ElevenLabs (audio.py), not a provider.

Backends (beats.json "provider"):
  higgsfield_cli  (default) the logged-in `higgsfield` CLI, app credits.
                  Default model Nano Banana 2 (`nano_banana_flash`, 1.5 credits at 1k);
                  `nano_banana_2_lite` is 1 credit (1k only).
  higgsfield_api  api.higgsfield.ai through the motion library's `scripts/higgs` client (USD).
                  Nano Banana 2 answers model_disabled on this API (2026-12-04), so the
                  default is Seedream 5.0 Pro; the cheaper option is Z-Image Turbo.
  kie             Kie.ai through the motion library's `kie` client (USD, 1 credit = $0.005).
                  Default Nano Banana 2 (`nano-banana-2`); cheaper `nano-banana-2-1`.

Spend guard:
  higgsfield_cli  priced with the free `generate cost` call, booked to
                  <project>/spend.jsonl, refused past "credit_cap" (credits; env
                  VOX_CREDIT_CAP, else DEFAULT_CAP).
  higgsfield_api, kie
                  priced first, then two checks, both must pass: the project's image cap
                  in USD ("usd_cap", env VOX_USD_CAP, else DEFAULT_USD_CAP) and the motion
                  library caps on its shared ledger (per call, per video, per day, PAUSE
                  file; ~/.config/motion-library/budget.json). Every charge is booked to
                  that shared ledger under the video id (beats.json "video", else
                  "vox-<project folder>") and to <project>/spend.jsonl.
The library is found through ~/.config/motion-library/root at run time; without it
the two library providers refuse with a clear message and higgsfield_cli still works.
Set VOX_DRY_RUN=1 to price and check every request without creating any job.

Image models: beats.json "image_model" takes the provider's own id, or "default" /
"cheap", or a Higgsfield CLI id (nano_banana_flash, nano_banana_2_lite), which maps to
the same class on the other providers.
Adding a backend: subclass Provider and add one registry entry.
"""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import time
from abc import ABC, abstractmethod
from importlib.machinery import SourceFileLoader

import higgsfield_cli

DEFAULT_CAP = 20.0          # Higgsfield app credits per project (higgsfield_cli)
DEFAULT_USD_CAP = 1.00      # USD of generated images per video (higgsfield_api, kie)
LIB_ROOT_FILE = os.path.expanduser("~/.config/motion-library/root")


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

    def pending_hint(self, job_id):
        return f"check job {job_id} later"


# Old upstream model ids still found in beats.json files -> Higgsfield job types.
MODEL_ALIASES = {
    "google/nano-banana-2/text-to-image": "nano_banana_flash",
    "google/nano-banana-2/edit": "nano_banana_flash",
    "nano_banana_2": "nano_banana_flash",
    "openai/gpt-image-2/text-to-image": "gpt_image_2",
    "openai/gpt-image-2/edit": "gpt_image_2",
    "nano-banana-2": "nano_banana_flash",        # the Kie id for the same model
    "default": "nano_banana_flash",
    "cheap": "nano_banana_2_lite",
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
        try:
            price = higgsfield_cli.cost(model, prompt, **params)   # free; validates params too
        except higgsfield_cli.HiggsfieldError as e:
            raise ProviderError(f"cannot price {model} on the Higgsfield CLI: {e}")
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

    def pending_hint(self, job_id):
        return f"check it with `higgsfield generate get {job_id}`"


# ---- motion library clients (higgsfield_api, kie) ---------------------------------

def library_root():
    """The motion library checkout, read from ~/.config/motion-library/root at run time."""
    if not os.path.exists(LIB_ROOT_FILE):
        raise ProviderError("motion library not found: ~/.config/motion-library/root is missing. "
                            "The higgsfield_api and kie providers price, cap and book through the "
                            "library's clients. Install the library, or use provider higgsfield_cli.")
    root = open(LIB_ROOT_FILE).read().strip()
    if not root or not os.path.isdir(root):
        raise ProviderError(f"motion library not found at '{root}' (named in "
                            f"~/.config/motion-library/root). Fix that file, or use provider "
                            f"higgsfield_cli.")
    return root


_CLIENTS = {}
_CLIENT_PATHS = {"higgs": ("scripts", "higgs"),
                 "kie": ("skills", "motion-media", "scripts", "kie.py")}   # what scripts/kie runs


def _client(name):
    """Import one library client as a module (loaded once, from the library on disk)."""
    if name not in _CLIENTS:
        path = os.path.join(library_root(), *_CLIENT_PATHS[name])
        if not os.path.isfile(path):
            raise ProviderError(f"motion library client missing: {path}")
        loader = SourceFileLoader(f"motionlib_{name}", path)
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        _CLIENTS[name] = mod
    return _CLIENTS[name]


def _call(fn, *a, **kw):
    """Run a client function. The clients stop with sys.exit on any refusal or HTTP
    error, and a timeout or dropped connection raises OSError; turn all of that into
    ProviderError so one bad call never kills the batch (and paid jobs still download)."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            out = fn(*a, **kw)
    except SystemExit as e:
        msg = e.code if isinstance(e.code, str) else err.getvalue().strip()
        raise ProviderError(msg or f"library client stopped (exit {e.code})")
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ProviderError(f"library client error: {type(e).__name__}: {e}")
    if err.getvalue():
        sys.stderr.write(err.getvalue())
    return out


def _bridge_key(name):
    """Hand the client a key from VOX_ENV_FILE or the repo .env when the environment has
    none. In-process only: never printed or written. Otherwise the client uses its own
    lookup (Brain/.env, library .env)."""
    if os.environ.get(name):
        return
    try:
        from envkeys import get_key
        os.environ[name] = get_key(name)
    except SystemExit:
        pass


def _curl_download(url, dest):
    subprocess.run(["curl", "-sSfL", "--retry", "3", "-o", dest, url], check=True)
    if not os.path.exists(dest) or os.path.getsize(dest) == 0:
        raise ProviderError(f"download produced an empty file: {url}")
    return dest


class LibraryProvider(Provider):
    """Shared spend logic for the providers that bill in USD through the motion library."""
    MODELS = {}          # model id -> {"fields": set of body fields it accepts, "edit": id for refs}
    ALIASES = {}

    def __init__(self, project_dir=None, cap=None, usd_cap=None, video=None):
        self.project_dir = project_dir
        env_cap = os.environ.get("VOX_USD_CAP")
        self.usd_cap = float(usd_cap if usd_cap is not None else env_cap if env_cap else DEFAULT_USD_CAP)
        self.dry = os.environ.get("VOX_DRY_RUN") == "1"
        self.ledger = os.path.join(project_dir, "spend.jsonl") if project_dir else None
        base = os.path.basename(os.path.normpath(project_dir)) if project_dir else "adhoc"
        self.video = video or f"vox-{base}"
        self.higgs = _client("higgs")        # caps and the shared ledger live here
        self._dry_jobs = {}
        self._jobs = {}          # job id -> (model, usd), for the refund row on a failed job
        self._adjusted = set()

    # ---- ledgers ----------------------------------------------------------------------
    def spent_usd(self):
        total = 0.0
        if self.ledger and os.path.exists(self.ledger):
            with open(self.ledger) as f:
                for line in f:
                    if line.strip():
                        total += float(json.loads(line).get("usd", 0))
        return total

    def _book(self, model, usd, job_id, note=""):
        """One row on the library's shared ledger, one in the project ledger."""
        _call(self.higgs.book, {"provider": self.name, "kind": "generation" if usd >= 0 else "adjust",
                                "video": self.video, "model": model, "usd_from": round(usd, 4),
                                "task": job_id, "source": "vox-director", "note": note})
        if self.ledger:
            os.makedirs(os.path.dirname(self.ledger), exist_ok=True)
            with open(self.ledger, "a") as f:
                f.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "provider": self.name,
                                    "model": model, "usd": round(usd, 4), "job_id": job_id,
                                    "video": self.video, "note": note}) + "\n")

    def _check(self, model, usd):
        already = self.spent_usd()
        if already + usd > self.usd_cap + 1e-9:
            raise ProviderError(f"image cap: ${already:.3f} spent + ${usd:.3f} for this image > "
                                f"usd_cap ${self.usd_cap:.2f}. Nothing was created. Raise usd_cap "
                                f"only with the owner's go.")
        _call(self.higgs.check_caps, self.video, usd)   # per call, per video, per day, PAUSE

    def _dry(self, model, usd):
        jid = f"dry-{len(self._dry_jobs) + 1}"
        self._dry_jobs[jid] = usd
        print(f"  [dry run] {self.name} {model} would cost ${usd:.4f} "
              f"(caps checked for video {self.video}, nothing created)")
        return jid

    # ---- models -----------------------------------------------------------------------
    def resolve_model(self, model):
        m = self.ALIASES.get(model or "default", model)
        if m != model and model:
            print(f"  [{self.name}] image_model {model} -> {m}")
        return m

    def image_params(self, model, aspect="16:9", resolution="1k"):
        return {"aspect_ratio": aspect, "resolution": resolution}

    def image_refs(self, refs):
        return {"refs": list(refs)}

    def download(self, url, dest):
        return _curl_download(url, dest)


# Higgsfield API body fields, confirmed 2026-12-04 with free estimate calls (a wrong
# type on a known field is refused; unknown fields are silently ignored, so only
# confirmed fields are sent).
HIGGS_MODELS = {
    "bytedance/seedream/v5.0/pro/text-to-image": {"fields": {"aspect_ratio", "resolution"},
                                                  "edit": "bytedance/seedream/v5.0/pro/edit"},
    "bytedance/seedream/v5.0/pro/edit": {"fields": {"resolution", "image_urls"}},
    "z-image/turbo": {"fields": {"aspect_ratio", "resolution", "seed"}, "edit": None},
    "alibaba/qwen-image-3/text-to-image": {"fields": {"aspect_ratio", "resolution", "seed",
                                                      "negative_prompt"},
                                           "edit": "alibaba/qwen-image-3/edit"},
    "alibaba/qwen-image-3/edit": {"fields": {"resolution", "seed", "negative_prompt", "image_urls"}},
}
# Answered 503 model_disabled on the estimate call (2026-12-04) and absent from GET /models.
HIGGS_DISABLED = {"nano-banana-2/text-to-image", "nano-banana-pro", "nano-banana-pro/edit"}


class HiggsfieldAPIProvider(LibraryProvider):
    name = "higgsfield_api"
    default_image_model = "bytedance/seedream/v5.0/pro/text-to-image"   # Nano Banana 2 is disabled here
    default_edit_model = "bytedance/seedream/v5.0/pro/edit"
    MODELS = HIGGS_MODELS
    ALIASES = {"default": default_image_model, "cheap": "z-image/turbo",
               "nano_banana_flash": default_image_model, "nano_banana_2_lite": "z-image/turbo",
               "nano-banana-2": default_image_model, "nano-banana-2-1": "z-image/turbo",
               "google/nano-banana-2/text-to-image": default_image_model,
               "google/nano-banana-2/edit": default_edit_model}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        _bridge_key("HIGGSFIELD_API_KEY")

    def submit_image(self, model, prompt, **params):
        model = self.resolve_model(model)
        if model in HIGGS_DISABLED:
            raise ProviderError(f"{model} answers model_disabled on the Higgsfield API; use "
                                f"provider higgsfield_cli or kie for Nano Banana")
        refs = params.pop("refs", None)
        spec = self.MODELS.get(model)
        if refs:
            if spec and "image_urls" not in spec["fields"]:
                edit = spec.get("edit")
                if not edit:
                    raise ProviderError(f"{model} takes no reference images; use the default model")
                model, spec = edit, self.MODELS[edit]
        body = {"prompt": prompt}
        for k, v in params.items():
            if spec is None or k in spec["fields"]:
                body[k] = v
        if refs:
            body["image_urls"] = list(refs)
        usd = self.price(model, body)                      # free; refuses unknown models
        self._check(model, usd)
        if self.dry:
            return self._dry(model, usd)
        r = _call(self.higgs.call, "POST", f"{self.higgs.BASE}/{model}", body)
        rid = r.get("request_id")
        self._book(model, usd, rid, note=prompt[:60])      # created: booked even without an id
        self._jobs[rid] = (model, usd)
        if not rid:
            raise ProviderError(f"no request_id in the response (cost booked): {json.dumps(r)[:200]}")
        print(f"  [higgsfield_api] {model} request {rid}: ${usd:.4f} "
              f"(project ${self.spent_usd():.3f} of ${self.usd_cap:.2f}, video {self.video})")
        return rid

    def price(self, model, body):
        """USD from the free estimate call. Image estimates answer {"usd": "0.054"} (a
        string), which the library's price() does not read (it takes numbers or a video
        rate table), so the string is read here; anything else goes to price()."""
        r = _call(self.higgs.call, "POST", f"{self.higgs.BASE}/estimate/{model}", body)
        try:
            return float(r["usd"])
        except (KeyError, TypeError, ValueError):
            return _call(self.higgs.price, model, body)[0]

    def get_status(self, job_id):
        if job_id.startswith("dry-"):
            return {"status": "completed", "output": None, "error": "dry run"}
        try:
            s = _call(self.higgs.call, "GET", f"{self.higgs.BASE}/requests/{job_id}/status")
        except Exception as e:                         # any polling error: keep polling
            return {"status": "pending", "output": None, "error": str(e)}   # transient: keep polling
        st = str(s.get("status", "")).lower()
        if st == "completed":
            url = (s.get("video") or {}).get("url") or ((s.get("images") or [{}])[0]).get("url")
            return {"status": "completed" if url else "failed", "output": url,
                    "error": None if url else "completed without an output url"}
        if st in ("failed", "nsfw", "canceled"):
            if job_id not in self._adjusted:               # same rule as the library client
                self._adjusted.add(job_id)
                model, usd = self._jobs.get(job_id, ("?", 0.0))
                self._book(model, -usd, job_id, note=f"{st}: assumed not charged (Higgsfield FAQ)")
            err = str(s.get("error") or "")
            # an empty API wallet fails every retry the same way: never resubmit it
            return {"status": "failed", "output": None, "error": json.dumps(s)[:300],
                    "final": "balance" in err.lower()}
        return {"status": "pending", "output": None, "error": None}

    def upload(self, path):
        if self.dry:
            return path
        return _call(self.higgs.upload, path)          # public URL for image_urls

    def pending_hint(self, job_id):
        return f"poll GET /requests/{job_id}/status (the library's scripts/higgs client)"


# Kie.ai image models, credits per image by resolution. Ids, fields and prices from the
# Kie docs and model pages, read 2026-12-04 (docs.kie.ai/market/google/nanobanana2 and
# .../nanobanana-2-1). The library's kie.py table names "google/nano-banana-2"; the docs
# name "nano-banana-2".
KIE_MODELS = {
    "nano-banana-2": {"1K": 8, "2K": 12, "4K": 18},
    "nano-banana-2-1": {"1K": 4, "2K": 6, "4K": 9},
}


class KieProvider(LibraryProvider):
    name = "kie"
    default_image_model = "nano-banana-2"
    default_edit_model = "nano-banana-2"     # references go in image_input (max 10)
    ALIASES = {"default": "nano-banana-2", "cheap": "nano-banana-2-1",
               "nano_banana_flash": "nano-banana-2", "nano_banana_2_lite": "nano-banana-2-1",
               "google/nano-banana-2": "nano-banana-2",
               "google/nano-banana-2/text-to-image": "nano-banana-2",
               "google/nano-banana-2/edit": "nano-banana-2"}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        _bridge_key("KIE_API_KEY")
        self.kie = _client("kie")

    def price(self, model, resolution):
        res = str(resolution or "1K").upper()
        if model not in KIE_MODELS:
            raise ProviderError(f"no price known for Kie model {model}; known: {list(KIE_MODELS)}")
        if res not in KIE_MODELS[model]:
            raise ProviderError(f"{model} has no {res}; one of {list(KIE_MODELS[model])}")
        credits = KIE_MODELS[model][res]
        return credits, round(credits * self.kie.CREDIT_USD, 4)

    def submit_image(self, model, prompt, **params):
        model = self.resolve_model(model)
        refs = params.pop("refs", None)
        res = str(params.get("resolution") or "1k").upper()
        credits, usd = self.price(model, res)
        self._check(model, usd)
        bal = float(_call(self.kie.req, "GET", f"{self.kie.API}/chat/credit").get("data") or 0)
        if bal < credits:
            raise ProviderError(f"Kie balance does not cover this image ({credits} credits). "
                                f"Nothing was created.")
        if self.dry:
            return self._dry(model, usd)
        inp = {"prompt": prompt, "aspect_ratio": params.get("aspect_ratio", "16:9"),
               "resolution": res, "output_format": "png"}
        if refs:
            inp["image_input"] = list(refs)[:10]
        r = _call(self.kie.req, "POST", f"{self.kie.API}/jobs/createTask", {"model": model, "input": inp})
        task = (r.get("data") or {}).get("taskId")
        self._book(model, usd, task, note=prompt[:60])     # created: booked even without an id
        if not task:
            raise ProviderError(f"no taskId in the response (cost booked): {json.dumps(r)[:200]}")
        print(f"  [kie] {model} task {task}: {credits} credits ${usd:.4f} "
              f"(project ${self.spent_usd():.3f} of ${self.usd_cap:.2f}, video {self.video})")
        return task

    def get_status(self, job_id):
        if job_id.startswith("dry-"):
            return {"status": "completed", "output": None, "error": "dry run"}
        try:
            state, urls, d = _call(self.kie.poll, job_id)
        except Exception as e:                         # any polling error: keep polling
            return {"status": "pending", "output": None, "error": str(e)}
        if state == "success":
            return {"status": "completed" if urls else "failed", "output": urls[0] if urls else None,
                    "error": None if urls else "success without a result url"}
        if state == "fail":           # left booked: the library client books no refund either
            return {"status": "failed", "output": None,
                    "error": str(d.get("failMsg") or d.get("failCode") or d)[:300]}
        return {"status": "pending", "output": None, "error": None}

    def upload(self, path):
        if self.dry:
            return path
        return _call(self.kie.upload, path)            # URL valid 24 h

    def pending_hint(self, job_id):
        lib = os.path.join(library_root(), "scripts", "kie")
        return f"check it with `\"{lib}\" status {job_id}`"


_REGISTRY = {"higgsfield_cli": HiggsfieldCLIProvider,
             "higgsfield_api": HiggsfieldAPIProvider,
             "kie": KieProvider}


def get_provider(name=None, project_dir=None, cap=None, usd_cap=None, video=None):
    """Return a Provider instance by name (default 'higgsfield_cli').
    cap is the credit cap (higgsfield_cli); usd_cap and video apply to the USD providers."""
    name = (name or "higgsfield_cli").lower()
    if name not in _REGISTRY:
        raise ProviderError(f"unknown provider '{name}'; available: {list(_REGISTRY)}")
    if name == "higgsfield_cli":
        return HiggsfieldCLIProvider(project_dir=project_dir, cap=cap)
    return _REGISTRY[name](project_dir=project_dir, usd_cap=usd_cap, video=video)


def run_jobs(prov, specs, *, poll_s=3, stall_s=90, max_retries=1, deadline_s=900):
    """Submit + poll a batch of jobs.

    specs: dict of key -> submit() callable returning a job id. A FAILED job is
    resubmitted up to `max_retries` times when the backend allows it (each resubmit
    is a new paid job and passes the caps again; a failure the backend marks "final",
    such as an empty wallet, is not). A job that is only slow is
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
            elif (status == "failed" and prov.resubmit_failed and not r.get("final")) or \
                    (stalled and prov.resubmit_stalled):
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
                  f"{prov.pending_hint(st[key]['pid'])}")
            done[key] = None
    return done
