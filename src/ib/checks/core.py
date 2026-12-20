"""LLM checks: one declaration per check, one call path, one cache, one reviewable history.

A *check* is a model call that decides something (with a required reason) or writes something (a *writer*). Every
check is declared once in `registry.py` (name, version, prompt file, output fields, model role, limits, what a failure
means). Callers never build prompts or parse model output themselves:

    from ib import checks
    r = await checks.run("coverage_relevance", {"title": ..., "summary": ..., ...})
    r.ok, r.out, r.reason          # r.ok False -> the call failed; apply the check's fail-closed rule

Cache key = sha256(check name, version, prompt-file hash, model, inputs) unless the caller passes `key` (used by checks
that keep an older cache file, e.g. an older cache file). Valid outputs are cached; failures are logged, never cached.
History: every model call (not cache hits) is appended to state/llm_calls/<check>.jsonl: time, key, input hash and
preview, model, output, reason, tokens, cost, error. `python -m ib.checks history <name>` shows it.

Replay (tests, no network): IB_CHECKS_REPLAY=<dir> serves outputs from <dir>/<check>.jsonl ({"key", "out"} lines)
and never calls a model; a missing key is a failed call.
"""
from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .. import config, prompts

TYPES = {"bool": bool, "str": str, "int": int, "float": (int, float), "list": list, "dict": dict}


@dataclass(frozen=True)
class Check:
    name: str
    version: str
    fields: dict[str, str]                 # required output fields -> type name in TYPES ("bool", "str", ...)
    description: str
    role: str = "check"                    # models.<role> in config/defaults.yaml (Azure first)
    kind: str = "check"                    # check (decides; reason required) | writer (writes text)
    reason_field: str | None = "reason"    # required for kind=check; None only for writers
    prompt: str | None = None              # prompts/checks/<prompt>.md (default: the check name)
    retries: int = 3                       # model calls per run() when the answer is not valid
    generate: dict = field(default_factory=dict)   # GenerateConfig overrides (temperature, max_tokens); {} = provider defaults
    max_input_chars: int = 60000           # per input value; longer values are an error, not silently cut
    fail_closed: str = ""                  # what callers do when r.ok is False (documented, enforced by the caller)
    cache_file: str | None = None          # extra cache file (repo-relative) kept for an older cache's keys
    validate: Callable[[dict, dict], list[str]] | None = None   # extra structural checks: (inputs, out) -> problems

    @property
    def prompt_file(self) -> str:
        return f"checks/{self.prompt or self.name}"

    def template(self) -> str:
        return prompts.load(self.prompt_file)


@dataclass
class Result:
    ok: bool
    out: dict
    reason: str
    model: str
    key: str
    cached: bool = False
    error: str | None = None
    cost_usd: float = 0.0
    account_status: int | None = None     # HTTP 401/402 from the provider (ib.models.ACCOUNT_STATUSES): no fallback


# ------------------------------------------------------------------------------------------------ helpers

def store_dir() -> Path:
    p = config.get("checks.store", "state/llm_calls")
    return Path(p) if str(p).startswith("/") else config.path("root") / p


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


def input_hash(inputs: dict) -> str:
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


INCIDENT_KEYS = ("incident", "incident_id", "slug", "instance", "iid")


def incident_of(inputs: dict) -> str | None:
    """The incident a check call is about, read from structured fields (never from text): an incident key of the
    inputs, or `identity.incident` of a JSON evidence bundle (provider_stop, src/ib/stops.py); else the current incident
    scope (ib.models.current_incident: `ib run` / `ib calibrate` set it). Used only for the no-Azure rule."""
    from .. import models  # noqa: PLC0415
    for k in INCIDENT_KEYS:
        if isinstance(inputs.get(k), str) and inputs[k]:
            return inputs[k]
    ev = inputs.get("evidence")
    if isinstance(ev, str) and ev.lstrip().startswith("{"):
        try:
            inc = ((json.loads(ev).get("identity") or {}).get("incident"))
        except (json.JSONDecodeError, AttributeError):
            inc = None
        if isinstance(inc, str) and inc:
            return inc
    return models.current_incident()


def model_spec(check: Check, model: str | None = None, incident: str | None = None):
    """Resolve the model: explicit argument > config checks.models.<name> > models.<role>. GPT models are never used
    through OpenRouter for checks (Azure credit first; owner rule), except where a configured reroute or the no-Azure
    rule (rerouted_from is set) says so. Raises models.AzureOnlyModel for an Azure-only model of a no-Azure incident."""
    from .. import models  # noqa: PLC0415
    spec = model or config.get(f"checks.models.{check.name}") or None
    ms = models.resolve(spec, role=check.role, incident=incident)
    if ms.provider == "openrouter" and ms.model.startswith("openai/") and not ms.rerouted_from:
        raise ValueError(f"check {check.name}: {ms.label()} is an OpenAI model on OpenRouter; use the Azure alias")
    return ms


def cache_key(check: Check, model_label: str, inputs: dict) -> str:
    blob = json.dumps({"check": check.name, "v": check.version, "prompt": prompts.sha(check.template()),
                       "model": model_label, "in": inputs}, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:32]


def parse_json(text: str) -> dict:
    """The JSON object in a model answer (parsing only; code fences and prose around it are ignored)."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("no JSON object in the answer")
    out = json.loads(m.group(0))
    if not isinstance(out, dict):
        raise ValueError("answer is not a JSON object")
    return out


def problems(check: Check, inputs: dict, out: dict) -> list[str]:
    p = []
    need = dict(check.fields)
    if check.reason_field:
        need.setdefault(check.reason_field, "str")
    for k, t in need.items():
        if k not in out:
            p.append(f"missing field '{k}'")
        elif not isinstance(out[k], TYPES[t]) or (t in ("int", "float") and isinstance(out[k], bool)):
            p.append(f"field '{k}' is not {t}")
    if check.reason_field and isinstance(out.get(check.reason_field), str) and not out[check.reason_field].strip():
        p.append("empty reason")
    if not p and check.validate:
        p += check.validate(inputs, out)
    return p


def reason_of(check: Check, out: dict) -> str:
    r = out.get(check.reason_field) if check.reason_field else None
    if isinstance(r, list):
        r = "; ".join(map(str, r))
    return str(r or "")[:500]


# ------------------------------------------------------------------------------------------------ store

class Store:
    """state/llm_calls/<check>.jsonl (append-only history; its valid outputs are the cache) + an optional older
    cache file with {"key", "out"} lines."""

    def __init__(self, check: Check):
        self.check = check
        self.path = store_dir() / f"{check.name}.jsonl"
        self.extra = (config.path("root") / check.cache_file) if check.cache_file else None
        self._cache: dict[str, dict] | None = None
        self._lock = threading.Lock()

    def _read(self, p: Path | None) -> None:
        if not p or not p.exists():
            return
        for line in open(p, encoding="utf-8"):
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            out = d.get("out")
            if isinstance(out, dict) and "error" not in out and d.get("ok", True):
                self._cache[d["key"]] = out

    def get(self, key: str) -> dict | None:
        with self._lock:
            if self._cache is None:
                self._cache = {}
                self._read(self.extra)
                self._read(self.path)
            return self._cache.get(key)

    def append(self, rec: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = [(self.path, rec)]
        if self.extra and rec.get("ok"):
            lines.append((self.extra, {"key": rec["key"], "out": rec["out"], "cost_usd": rec.get("cost_usd", 0.0),
                                       "at": rec["at"]}))
        for p, r in lines:
            with open(p, "a", encoding="utf-8") as f:
                fcntl.flock(f, fcntl.LOCK_EX)       # many processes (eval workers) append to one history
                f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
                f.flush()
                fcntl.flock(f, fcntl.LOCK_UN)
        if rec.get("ok"):
            with self._lock:
                if self._cache is not None:
                    self._cache[rec["key"]] = rec["out"]


_STORES: dict[str, Store] = {}
_MODELS: dict[tuple, Any] = {}


def store(check: Check) -> Store:
    s = _STORES.get(check.name)
    if s is None or s.path != store_dir() / f"{check.name}.jsonl":
        s = _STORES[check.name] = Store(check)
    return s


def _replay(check: Check, key: str) -> dict | None:
    d = Path(os.environ["IB_CHECKS_REPLAY"])
    f = d / f"{check.name}.jsonl"
    if f.exists():
        for line in open(f, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                if r.get("key") == key:
                    return r.get("out")
    return None


def _model(ms, gen: dict):
    from .. import models  # noqa: PLC0415
    k = (ms.label(), json.dumps(gen, sort_keys=True), id(asyncio.get_running_loop()))
    if k not in _MODELS:
        config.setup_runtime_env()
        _MODELS[k] = models.get_model(ms, role="check", **gen)   # a grading role (grading key fallback)
    return _MODELS[k]


def _cost(ms, usage) -> float:
    try:
        from .. import pricing  # noqa: PLC0415
        return float(pricing.price_for(ms).cost(usage)) if usage else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


# ------------------------------------------------------------------------------------------------ run

async def run(check: Check | str, inputs: dict, *, model: str | None = None, key: str | None = None,
              refresh: bool = False, caller: str = "") -> Result:
    """Run one check. Never raises for model/parse failures: returns Result(ok=False, error=...). The exception: a
    provider account error (HTTP 401/402) inside an Inspect sample raises ib.models.ProviderAccountError, so the sample
    ends as an error; outside a sample it returns Result(ok=False, account_status=...) with no fallback call."""
    from .registry import get  # noqa: PLC0415
    check = get(check) if isinstance(check, str) else check
    inputs = {k: ("" if v is None else v) for k, v in inputs.items()}
    too_long = [k for k, v in inputs.items() if len(str(v)) > check.max_input_chars]
    from .. import models  # noqa: PLC0415
    inc = incident_of(inputs)
    try:
        ms = model_spec(check, model, incident=inc)
        fb = fallback_spec(check, ms, model, incident=inc)
    except models.AzureOnlyModel as ex:   # no-Azure incident, Azure-only check model: the fallback model answers
        ms, fb = fallback_spec(check, None, model, incident=inc), None
        if ms is None:
            return Result(False, {}, "", "", key or "", error=f"no usable model: {ex}")
    label = ms.label()
    caller_key = key is not None
    key = key or cache_key(check, label, inputs)
    if too_long:
        return Result(False, {}, "", label, key, error=f"input too long: {too_long}")
    st = store(check)
    fb_key = (key if caller_key else cache_key(check, fb.label(), inputs)) if fb else None
    if os.environ.get("IB_CHECKS_REPLAY"):
        out = _replay(check, key) or (_replay(check, fb_key) if fb_key else None)
        if out is None:
            return Result(False, {}, "", label, key, error="no recorded output (replay mode)")
        bad = problems(check, inputs, out)
        return Result(not bad, out, reason_of(check, out), label, key, cached=True, error="; ".join(bad) or None)
    if not refresh:
        for k, lab in ((key, label), (fb_key, fb.label() if fb else None)):
            out = st.get(k) if k else None
            if out is not None:
                return Result(True, out, reason_of(check, out), lab, k, cached=True)
    if os.environ.get("IB_CHECKS_OFFLINE"):
        return Result(False, {}, "", label, key, error="offline: no cached output")
    prompt = prompts.render(check.template(), {k: str(v) for k, v in inputs.items()})
    r, provider_failed = await _call(check, ms, prompt, inputs, key, caller)
    if r.account_status:
        # 401/402: the provider account, not the model. No fallback model (switching models is wrong here); inside an
        # ib run / ib mini sample the sample errors instead of failing closed into a result (2026-12-18)
        if models.in_sample():
            raise models.ProviderAccountError(r.account_status, label, f"check {check.name}", r.error or "")
        return r
    if r.ok or not fb or not provider_failed:
        return r
    # the primary model is unavailable (an API error, not a bad answer): one model from the fallback chain
    r2, _ = await _call(check, fb, prompt, inputs, fb_key, caller, note=f"fallback after: {r.error}"[:300])
    return r2


def fallback_spec(check: Check, primary, explicit: str | None, incident: str | None = None):
    """config checks.fallback (a model alias) when it differs from the primary; None to disable (or when the fallback
    itself is Azure-only for a no-Azure incident)."""
    from .. import models  # noqa: PLC0415
    name = config.get("checks.fallback") or None
    if not name:
        return None
    try:
        fb = models.resolve(name, role=check.role, incident=incident)
    except models.AzureOnlyModel:
        return None
    return None if primary is not None and fb.label() == primary.label() else fb


def _no_retry(ex: Exception) -> bool:
    """API errors that a retry cannot fix (structured status codes: auth, policy blocks, bad request)."""
    return getattr(ex, "status_code", None) in (400, 401, 403)


async def _call(check: Check, ms, prompt: str, inputs: dict, key: str, caller: str, note: str = "") -> tuple[Result, bool]:
    """Model calls for one run (retries on invalid answers and transient errors). Returns (result, provider_failed)."""
    from .. import models  # noqa: PLC0415
    label = ms.label()
    err, out, cost, tokens, raw, provider_failed = None, None, 0.0, {"input": 0, "output": 0}, "", False
    account = None
    try:
        m = _model(ms, check.generate)
    except Exception as ex:  # noqa: BLE001
        m, err, provider_failed = None, f"model setup failed: {type(ex).__name__}: {str(ex)[:200]}", True
    for _ in range(max(1, check.retries) if m else 0):
        try:
            res = await m.generate(prompt)
            raw = res.completion or ""
            cost += _cost(ms, res.usage)
            if res.usage:
                tokens["input"] += res.usage.input_tokens or 0
                tokens["output"] += res.usage.output_tokens or 0
            provider_failed = False
            cand = parse_json(raw)
            bad = problems(check, inputs, cand)
            if bad:
                err = "invalid answer: " + "; ".join(bad)
                continue
            out, err = cand, None
            break
        except json.JSONDecodeError as ex:
            err = f"invalid JSON: {ex}"
        except ValueError as ex:
            err = f"invalid answer: {ex}"
        except Exception as ex:  # noqa: BLE001
            err, provider_failed = f"{type(ex).__name__}: {str(ex)[:300]}", True
            if (st := models.http_status(ex)) in models.ACCOUNT_STATUSES:
                account = st
                break
            if _no_retry(ex):
                break
    ok = out is not None
    rec = {"at": _now(), "check": check.name, "version": check.version, "prompt_sha": prompts.sha(check.template()),
           "key": key, "input_hash": input_hash(inputs), "input_preview": _preview(inputs), "model": label,
           "ok": ok, "out": out if ok else {"error": err}, "reason": reason_of(check, out) if ok else "",
           "error": err, "raw_tail": "" if ok else raw[-400:], "tokens": tokens, "cost_usd": round(cost, 6),
           "caller": caller, "note": note}
    if account:
        rec["account_status"] = account
    if sk := models.served_key(label):   # which key served it (routing.grading_fallback; ib cost report accounts)
        rec["served_key"] = sk
    store(check).append(rec)
    if not ok:
        return Result(False, {}, "", label, key, error=err, cost_usd=cost, account_status=account), provider_failed
    return Result(True, out, reason_of(check, out), label, key, cost_usd=cost), False


def _preview(inputs: dict, n: int = 240) -> str:
    s = " | ".join(f"{k}={' '.join(str(v).split())[:120]}" for k, v in inputs.items())
    return s[:n]


async def run_many(check: Check | str, inputs: list[dict], *, conc: int = 8, keys: list[str] | None = None,
                   **kw) -> list[Result]:
    sem = asyncio.Semaphore(conc)

    async def one(i, x):
        async with sem:
            return await run(check, x, key=keys[i] if keys else None, **kw)
    return list(await asyncio.gather(*(one(i, x) for i, x in enumerate(inputs))))


# one background event loop for synchronous callers (page builders, threads): model clients stay on one loop
_LOOP: asyncio.AbstractEventLoop | None = None
_LOOP_LOCK = threading.Lock()


def _loop() -> asyncio.AbstractEventLoop:
    global _LOOP
    with _LOOP_LOCK:
        if _LOOP is None or _LOOP.is_closed():
            _LOOP = asyncio.new_event_loop()
            threading.Thread(target=_LOOP.run_forever, daemon=True, name="ib-checks").start()
    return _LOOP


def run_sync(coro_or_check, inputs: dict | None = None, **kw):
    """Synchronous wrapper: run_sync("name", {...}) -> Result, or run_sync(<coroutine>) -> its value."""
    coro = run(coro_or_check, inputs or {}, **kw) if not asyncio.iscoroutine(coro_or_check) else coro_or_check
    return asyncio.run_coroutine_threadsafe(coro, _loop()).result()


def run_many_sync(check: Check | str, inputs: list[dict], **kw) -> list[Result]:
    return run_sync(run_many(check, inputs, **kw))


@contextlib.contextmanager
def offline():
    """Tests: forbid model calls (replay or cache only)."""
    old = os.environ.get("IB_CHECKS_OFFLINE")
    os.environ["IB_CHECKS_OFFLINE"] = "1"
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("IB_CHECKS_OFFLINE", None)
        else:
            os.environ["IB_CHECKS_OFFLINE"] = old
