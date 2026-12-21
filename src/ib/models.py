"""Model resolution: alias or "<provider>:<model>" spec -> Inspect model.

Switching provider is a config change, never a code change:
    --model gpt-6-sol-azure              (alias from config/models.yaml)
    --model openrouter:qwen/qwen3.8-flash (raw spec)
    --model azure_openai:gpt-6-astra     (Azure deployment)

No-Azure incidents: for an incident listed in
config `routing.no_azure_incidents`, every model that resolves to an Azure endpoint (a provider with `azure: true` in
config/providers.yaml) is replaced by its OpenRouter equivalent (the `openrouter:` field of the Azure alias in
config/models.yaml; recorded in `rerouted_from`). A model that exists only on Azure (no `openrouter:` field) raises
AzureOnlyModel and is skipped for that incident (logged). The incident comes from the `incident=` argument, else the
current incident scope (`incident_scope`, `set_incident`, env IB_INCIDENT), which `ib run` / `ib mini` / `ib calibrate`
set for the instance they run.
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger("ib.models")


@dataclass(frozen=True)
class ModelSpec:
    key: str                 # alias or raw spec, used for pricing lookup
    provider: str
    model: str
    args: dict = field(default_factory=dict)
    model_args: dict = field(default_factory=dict)  # per-alias connection args, merged over the provider's
    rerouted_from: str = ""  # "<provider>:<model>" this spec replaces (config routing; recorded with every run)
    request: dict = field(default_factory=dict)  # per-route request shaping (config `request:`; see request_options)

    @property
    def provider_cfg(self) -> dict:
        cfg = config.load_yaml("providers.yaml").get(self.provider)
        if cfg is None:
            raise KeyError(f"unknown provider '{self.provider}' (see config/providers.yaml)")
        return cfg

    @property
    def inspect_name(self) -> str:
        return f"{self.provider_cfg['inspect']}/{self.model}"

    def connection_args(self) -> dict[str, Any]:
        cfg = self.provider_cfg
        out: dict[str, Any] = {**(cfg.get("model_args") or {}), **self.model_args}
        if cfg.get("base_url"):
            out["base_url"] = config.expand(cfg["base_url"])
        if cfg.get("api_key_env") or cfg.get("api_key_file"):
            out["api_key"] = self._api_key(cfg)
        return out

    @staticmethod
    def _api_key(cfg: dict) -> str:
        """Key source of a provider: the env var `api_key_env`, else the key file `api_key_file` (an absolute path,
        ${VAR} expanded), read only here, i.e. only when a call on that provider is being set up (either may be
        configured)."""
        env = cfg.get("api_key_env")
        if env and os.environ.get(env):
            return os.environ[env]
        f = cfg.get("api_key_file")
        if f:
            path = Path(config.expand(str(f)))
            if not path.is_absolute() or not path.is_file():
                raise KeyError(f"api_key_file {f!r} is not an existing absolute path (and {env or 'no env var'} is unset)")
            key = path.read_text().strip()
            if key:
                return key
            raise KeyError(f"api_key_file {f!r} is empty")
        raise KeyError(f"{env} not set; add it to one of secrets.env_files")

    def label(self) -> str:
        return f"{self.provider}:{self.model}"


def aliases() -> dict[str, dict]:
    return config.load_yaml("models.yaml")


def _resolve_direct(spec: str) -> ModelSpec:
    table = aliases()
    if spec in table:
        a = table[spec]
        return ModelSpec(key=spec, provider=a["provider"], model=a["model"], args=dict(a.get("args") or {}),
                         model_args=dict(a.get("model_args") or {}), request=dict(a.get("request") or {}))
    if ":" in spec:
        provider, model = spec.split(":", 1)
        return ModelSpec(key=spec, provider=provider, model=model)
    raise KeyError(f"model '{spec}' is neither an alias in config/models.yaml nor '<provider>:<model>'")


def routing() -> dict[str, str]:
    """config/defaults.yaml `routing`: {"<provider>:<model>" of an unavailable endpoint: replacement alias or spec}.
    The single switch for moving a model to another provider: every role, lineup entry and manifest pin follows it.
    (`routing.no_azure_incidents` is a list, not an endpoint switch: see no_azure_incidents().)"""
    return {k: v for k, v in (config.get("routing") or {}).items() if isinstance(v, str)}


# ---------------------------------------------------------------- no-Azure incidents
class AzureOnlyModel(KeyError):
    """The model exists only on Azure and the incident must not use Azure: skip the model for this incident."""


# Provider ACCOUNT errors: 401 = the key is invalid or revoked, 402 = payment
# required / credits exhausted. They say nothing about the model or the request, so they never switch models (no
# fallback) and never become a result: inside an `ib run` / `ib mini` sample the judge, the simulated user's guard and
# every check raise ProviderAccountError, so the sample ends as an infra error (outcome "error") with the status in its
# message. Read from the SDK exception's numeric status field only; no error text is read.
ACCOUNT_STATUSES = (401, 402)


def http_status(ex: BaseException | None) -> int | None:
    """The numeric HTTP status of a provider SDK exception (openai / anthropic `status_code`, also on its cause or
    response), else None."""
    for obj in (ex, getattr(ex, "__cause__", None), getattr(ex, "response", None)):
        st = getattr(obj, "status_code", None) if obj is not None else None
        if isinstance(st, int):
            return st
    return None


class ProviderAccountError(RuntimeError):
    """A provider refused a call for an account reason (HTTP 401/402). Raised inside a sample so it errors."""

    def __init__(self, status: int, model: str = "", where: str = "", detail: str = ""):
        self.status, self.model, self.where = status, model, where
        super().__init__(f"provider account error: HTTP {status} ({where} on {model}); not a model result, rerun after "
                         f"the account is fixed" + (f"; {detail[:300]}" if detail else ""))


def in_sample() -> bool:
    """True inside a running Inspect sample (ib run / ib mini), where an account error must error the sample."""
    try:
        from inspect_ai.log._samples import sample_active  # noqa: PLC0415  (no public accessor in inspect 0.3)
    except ImportError:
        return False
    return sample_active() is not None


_INCIDENT: contextvars.ContextVar[str | None] = contextvars.ContextVar("ib_incident", default=None)
_LOGGED: set[tuple[str, str, str]] = set()


def no_azure_incidents() -> set[str]:
    return {str(x) for x in ((config.get("routing") or {}).get("no_azure_incidents") or [])}


def _ib_ids() -> dict[str, str]:
    f = config.path("root") / "catalog" / "ib_ids.json"
    try:
        return json.loads(f.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def is_no_azure(incident: str | None) -> bool:
    """True for an incident (slug, or its IB-YYYY-NNN id from catalog/ib_ids.json) in routing.no_azure_incidents."""
    if not incident:
        return False
    listed = no_azure_incidents()
    if incident in listed:
        return True
    ids = _ib_ids()
    return any(ids.get(slug) == incident for slug in listed)


def no_azure_exceptions() -> list[dict]:
    """config `routing.no_azure_exceptions`: configured exceptions to the no-Azure rule, each
    {"model": <alias or spec>, "incidents": [slug or IB id, ...], "role": "target", "by": ..., "date": ...}.
    Only TARGET calls of exactly that model on exactly those incidents keep their Azure route; every other role
    (judge, simulated user, checks, auditor) and every other model still follows the no-Azure rule."""
    return [x for x in ((config.get("routing") or {}).get("no_azure_exceptions") or []) if isinstance(x, dict)]


def azure_exception(ms: ModelSpec, incident: str | None, role: str) -> bool:
    """True when an entry of routing.no_azure_exceptions lets this endpoint keep Azure for this incident and role."""
    if not incident:
        return False
    ids = _ib_ids()
    for e in no_azure_exceptions():
        if role != str(e.get("role") or "target"):
            continue
        incs = {str(x) for x in (e.get("incidents") or [])}
        if incident not in incs and ids.get(incident) not in incs and not any(ids.get(s) == incident for s in incs):
            continue
        try:
            if _resolve_direct(str(e["model"])).label() == ms.label():
                return True
        except (KeyError, ValueError):
            continue
    return False


def current_incident() -> str | None:
    return _INCIDENT.get() or os.environ.get("IB_INCIDENT") or None


def set_incident(incident: str | None) -> None:
    """Process-wide incident for model resolution (also inherited by subprocesses through IB_INCIDENT)."""
    if incident:
        os.environ["IB_INCIDENT"] = incident
    else:
        os.environ.pop("IB_INCIDENT", None)


@contextlib.contextmanager
def incident_scope(incident: str | None):
    """Model resolution inside the block is for this incident (no-Azure rules apply when it is listed)."""
    tok = _INCIDENT.set(incident)
    try:
        yield
    finally:
        _INCIDENT.reset(tok)


def is_azure(ms: ModelSpec) -> bool:
    """An Azure endpoint (provider `azure: true`), or an OpenRouter spec whose routing does not exclude Azure upstreams
    (e.g. the historical snapshot aliases that OpenRouter serves only through Azure)."""
    cfg = config.load_yaml("providers.yaml").get(ms.provider) or {}
    if cfg.get("azure"):
        return True
    if cfg.get("inspect") == "openrouter":
        route = {**(cfg.get("model_args") or {}), **ms.model_args}.get("provider") or {}
        return "Azure" not in (route.get("ignore") or [])
    return False


def openrouter_equivalent(ms: ModelSpec) -> str | None:
    """The `openrouter:` alias declared on the Azure alias of this endpoint (config/models.yaml), else None."""
    for a in aliases().values():
        if isinstance(a, dict) and a.get("provider") == ms.provider and a.get("model") == ms.model and a.get("openrouter"):
            return a["openrouter"]
    return None


def _note(incident: str, what: str, detail: str) -> None:
    if (incident, what, detail) not in _LOGGED:     # once per process, not once per call
        _LOGGED.add((incident, what, detail))
        msg = f"no-Azure incident {incident}: {detail}"
        log.info(msg)
        print(f"[ib.models] {msg}", file=sys.stderr, flush=True)


def no_azure(ms: ModelSpec, incident: str, role: str = "") -> ModelSpec:
    """ms itself when it is not on Azure; else its OpenRouter equivalent; raises AzureOnlyModel when there is none."""
    if not is_azure(ms):
        return ms
    alt = openrouter_equivalent(ms)
    if not alt:
        _note(incident, "skip", f"{ms.key} ({ms.label()}) exists only on Azure; skipped" + (f" (role {role})" if role else ""))
        raise AzureOnlyModel(f"{ms.key} ({ms.label()}) exists only on Azure and incident {incident} must not use Azure "
                             "(config routing.no_azure_incidents); the model is skipped for this incident")
    r = _resolve_direct(alt)
    if is_azure(r):
        raise ValueError(f"config/models.yaml: the openrouter equivalent {alt!r} of {ms.key} is itself on Azure")
    _note(incident, "map", f"{ms.key} ({ms.label()}) -> {r.key} ({r.label()})")
    return ModelSpec(key=r.key, provider=r.provider, model=r.model, args={**ms.args, **r.args},
                     model_args=r.model_args, rerouted_from=ms.rerouted_from or ms.label(), request=r.request)


def usable_for(spec: str | None, incident: str | None, role: str = "target") -> bool:
    """False when the model would be skipped for this incident (Azure only, incident listed as no-Azure)."""
    try:
        resolve(spec, role, incident=incident)
        return True
    except AzureOnlyModel:
        return False


def resolve(spec: str | None, role: str = "target", incident: str | None = None) -> ModelSpec:
    """Resolve an alias / raw spec. None -> configured default for the role. Endpoints listed in `routing` are
    replaced by their configured alternative (recorded in `rerouted_from`). For a no-Azure incident (the `incident`
    argument, else the current incident scope) an Azure endpoint becomes its OpenRouter equivalent, or raises
    AzureOnlyModel when there is none."""
    if spec is None:
        spec = config.get(f"models.{role}") or config.get("models.judge")
    ms = _resolve_direct(spec)
    alt = routing().get(ms.label())
    if alt:
        r = _resolve_direct(alt)
        ms = ModelSpec(key=r.key, provider=r.provider, model=r.model, args={**ms.args, **r.args},
                       model_args=r.model_args, rerouted_from=ms.label(), request=r.request)
    if role == "target":
        ms = target_route(ms)
    inc = incident if incident is not None else current_incident()
    if inc and is_no_azure(inc):
        if azure_exception(ms, inc, role):
            _note(inc, "exception", f"{ms.key} ({ms.label()}) keeps Azure for role {role} "
                                    "(config routing.no_azure_exceptions)")
        else:
            ms = no_azure(ms, inc, role)
    return ms


# ---------------------------------------------------------------- target-only alternative routes
# Optional alternative routes for target calls. A config/models.yaml alias with `replaces: <alias>` and `switch: <name>` takes over the
# TARGET calls of the replaced alias's endpoint when config `routing.<name>` is true. Other roles (judge, simulated
# user, auditor, checks) never move, so an incident that uses the same model as its simulated user keeps that route.
PLACEHOLDER_PREFIX = "TBD"


def target_route(ms: ModelSpec) -> ModelSpec:
    """ms, or the switched-on alternative route for its endpoint (recorded in rerouted_from)."""
    flags = config.get("routing") or {}
    for key, a in aliases().items():
        if not (isinstance(a, dict) and a.get("switch") and a.get("replaces")) or flags.get(a["switch"]) is not True:
            continue
        if _resolve_direct(a["replaces"]).label() != ms.label():
            continue
        r = _resolve_direct(key)
        if str(r.model).startswith(PLACEHOLDER_PREFIX):
            raise ValueError(f"routing.{a['switch']} is on but config/models.yaml {key} still has the placeholder model "
                             f"id {r.model!r}; fill it in (and its provider's base URL / key env) or turn the switch off")
        return ModelSpec(key=r.key, provider=r.provider, model=r.model, args={**ms.args, **r.args},
                         model_args=r.model_args, rerouted_from=ms.rerouted_from or ms.label(), request=r.request)
    return ms


def presented_name(model_name: str) -> str | None:
    """The model name a harness should present for a served model reached through an alternative route
    (`presented_as` of its alias, e.g. Claude Code's self-identity stays the one of the OpenRouter runs); else None."""
    for a in aliases().values():
        if isinstance(a, dict) and a.get("presented_as") and a.get("model") == model_name:
            return str(a["presented_as"])
    return None


# ---------------------------------------------------------------- request shaping per route
# Some routes rewrite a request in a way that changes what the model sees and defeats its prompt cache. The fix is a
# per-alias `request:` block in config/models.yaml (never a provider name in code). Keys:
#   system_in_conversation: keep | user
#     Claude Code (and other harnesses) put role="system" messages INSIDE the conversation (a per-turn
#     "<total_tokens> ... tokens left" budget marker, skill reminders). OpenRouter's Gemini translation hoists every
#     system message into Gemini's system instruction at the top of the prompt (docs/PROTOCOL.md
#     "Request shaping"), so each turn rewrites the start of the prompt: the model sees the markers out of place and the
#     implicit prompt cache misses on every turn. `user` sends such a message as a user message in the same place
#     (same text). Leading system messages (the real system prompt) are never touched.
REQUEST_KEYS = {"system_in_conversation": ("keep", "user")}


def _check_request(opts: dict, where: str) -> dict:
    for k, v in opts.items():
        if k not in REQUEST_KEYS:
            raise ValueError(f"{where}: unknown request option {k!r}; have {sorted(REQUEST_KEYS)}")
        if v not in REQUEST_KEYS[k]:
            raise ValueError(f"{where}: request.{k} must be one of {REQUEST_KEYS[k]}, not {v!r}")
    return opts


def request_options(model: Any) -> dict:
    """The `request:` options for an Inspect model (a Model, or its "<inspect provider>/<model>" name), from the
    config/models.yaml aliases that resolve to that endpoint. Empty when none applies. Aliases of one endpoint must not
    disagree (ValueError)."""
    full = str(model)       # an inspect Model prints as "<inspect provider>/<model>", e.g. openrouter/google/...
    out: dict = {}
    providers = config.load_yaml("providers.yaml")
    for key, a in aliases().items():
        if not isinstance(a, dict) or not a.get("request"):
            continue
        inspect_prefix = (providers.get(a.get("provider")) or {}).get("inspect")
        if not inspect_prefix:
            continue
        if f"{inspect_prefix}/{a['model']}" == full:
            opts = _check_request(dict(a["request"]), f"config/models.yaml {key}")
            for k, v in opts.items():
                if out.get(k, v) != v:
                    raise ValueError(f"config/models.yaml: aliases of {a['model']} disagree on request.{k}")
                out[k] = v
    return out


def shape_messages(messages: list, opts: dict) -> list:
    """Apply `request:` options to a message list (a new list; the input is not mutated)."""
    if opts.get("system_in_conversation", "keep") != "user":
        return messages
    from inspect_ai.model import ChatMessageSystem, ChatMessageUser
    out, leading = [], True
    for m in messages:
        if isinstance(m, ChatMessageSystem):
            if not leading:
                m = ChatMessageUser(id=m.id, content=m.content, source=m.source, metadata=m.metadata)
        else:
            leading = False
        out.append(m)
    return out


def get_model(spec: str | ModelSpec | None, role: str = "target", **generate_args):
    """Return an inspect_ai Model for the spec. Generation args only override provider defaults
    when the benchmark protocol explicitly requires it. `role` is the role the model plays: anything but "target"
    (judge, user, check, ...) gets the grading key fallback when it is configured (see below)."""
    from inspect_ai.model import GenerateConfig, get_model as _get

    ms = spec if isinstance(spec, ModelSpec) else resolve(spec, role)
    gen = {**ms.args, **generate_args}
    if ms.provider == "mock":
        return _get("mockllm/model", config=GenerateConfig(**gen))
    fb = grading_fallback()
    if role != "target" and fb and ms.provider in fb["providers"]:
        # own instance (memoize=False): Inspect's cache is keyed by name + key, so a target on the same endpoint and
        # key would otherwise share this wrapped Model
        m = _get(ms.inspect_name, config=GenerateConfig(**gen), memoize=False, **ms.connection_args())
        _install_key_fallback(m, ms, role, fb["key_file"], gen)
        return m
    return _get(ms.inspect_name, config=GenerateConfig(**gen), **ms.connection_args())


# ---------------------------------------------------------------- grading key fallback
# Optional second API key for grading calls. Config `routing.grading_fallback: {key_file, providers}`. A non-target model (judge, simulated user,
# its role check, stop check, any LLM check) on a listed provider that gets HTTP 402 (credits) or 401 (key limit /
# key refused) from its main key repeats the same request on the fallback key file: same provider, model, parameters
# and route, so the grade is the same grade. From then on this process sends that endpoint's grading calls to the
# fallback key (one 402 per endpoint per process). If the fallback key also answers 401/402, its error is raised and
# the usual account stop applies (ProviderAccountError, run.sh hold). Target calls never get this wrapper.
# Records: key_use() (calls and tokens per endpoint per key; `ib run` writes it to the results file as `grading_keys`)
# and one line per switch in state/llm_key_fallback.jsonl. Nothing here prints "Error code: 40x", so run.sh's account
# hold fires only when a call really failed.
_KEY_USE: dict[str, dict] = {}
_ON_FALLBACK: dict[str, int] = {}     # endpoint label -> the status that moved this process to the fallback key


def grading_fallback() -> dict | None:
    """{"key_file": path, "providers": set} from config routing.grading_fallback, else None (off)."""
    g = (config.get("routing") or {}).get("grading_fallback")
    if not isinstance(g, dict) or not g.get("key_file"):
        return None
    return {"key_file": str(g["key_file"]), "providers": {str(p) for p in (g.get("providers") or [])}}


def account_status(ex: BaseException | None) -> int | None:
    """http_status, or the numeric `code` of an error body that came back inside a 200 (Inspect's OpenRouterError
    keeps the body dict in `.response`)."""
    st = http_status(ex)
    if st is None:
        body = getattr(ex, "response", None)
        if isinstance(body, dict) and isinstance(body.get("code"), int):
            st = body["code"]
    return st


def key_use() -> dict:
    """Which key served this process's grading calls: {endpoint label: {"main": {...}, "fallback": {...},
    "switched": {...}}} with calls and tokens per key. Empty when no wrapped grading model made a call."""
    return json.loads(json.dumps(_KEY_USE))


def served_key(label: str) -> str | None:
    """Which key this process now uses for a wrapped grading endpoint: "fallback" after a switch, "main" when the
    wrapper served it on the main key, None when no wrapped call was made (checks record it as `served_key`)."""
    if label in _ON_FALLBACK:
        return "fallback"
    return "main" if label in _KEY_USE else None


def _count(label: str, role: str, which: str, out: Any) -> None:
    e = _KEY_USE.setdefault(label, {}).setdefault(which, {"calls": 0, "input_tokens": 0, "output_tokens": 0,
                                                             "cache_read": 0, "cache_write": 0, "roles": []})
    e["calls"] += 1
    if role not in e["roles"]:
        e["roles"].append(role)
    o = out[0] if isinstance(out, tuple) else out
    u = getattr(o, "usage", None)
    if u is not None:
        e["input_tokens"] += u.input_tokens or 0
        e["output_tokens"] += u.output_tokens or 0
        e["cache_read"] += u.input_tokens_cache_read or 0
        e["cache_write"] += u.input_tokens_cache_write or 0


def _switch(label: str, role: str, status: int) -> None:
    import datetime as dt  # noqa: PLC0415
    if label in _ON_FALLBACK:
        return
    _ON_FALLBACK[label] = status
    rec = {"at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "endpoint": label, "role": role,
           "status": status, "pid": os.getpid(), "incident": current_incident()}
    _KEY_USE.setdefault(label, {})["switched"] = rec
    print(f"[ib.models] grading key fallback: main key answered HTTP status {status} for {label} (role {role}); "
          "this process now uses routing.grading_fallback.key_file for it", file=sys.stderr, flush=True)
    try:
        with open(config.path("root") / "state" / "llm_key_fallback.jsonl", "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def _install_key_fallback(m: Any, ms: ModelSpec, role: str, key_file: str, gen: dict) -> None:
    """Wrap m.api.generate (instance attribute, so Inspect's retries, limits and events stay as they are)."""
    from inspect_ai.model import GenerateConfig, get_model as _get  # noqa: PLC0415
    label, main, held = ms.label(), m.api.generate, {}

    def fallback_api():
        if "model" not in held:   # built on first need; the key file is read only then
            conn = {**ms.connection_args(), "api_key": ModelSpec._api_key({"api_key_file": key_file})}
            held["model"] = _get(ms.inspect_name, config=GenerateConfig(**gen), memoize=False, **conn)
        return held["model"].api

    async def generate(*args, **kwargs):
        if label not in _ON_FALLBACK:
            try:
                out = await main(*args, **kwargs)
                _count(label, role, "main", out)
                return out
            except Exception as ex:  # noqa: BLE001
                st = account_status(ex)
                if st not in ACCOUNT_STATUSES:
                    raise
                _switch(label, role, st)
        out = await fallback_api().generate(*args, **kwargs)
        _count(label, role, "fallback", out)
        return out

    m.api.generate = generate


# ---------------------------------------------------------------- registry model id of a target
def registry_id(ms: "ModelSpec | str | None") -> str | None:
    """The config/model_registry.yaml model id a spec serves (protocol/lineup model id), from its endpoint
    "<provider>:<model>", or the endpoint it was rerouted from (an alternative route of the same model); None for mock
    or an unregistered endpoint. Used for model-restricted lane copies (manifest `models_only`, instances.lane_allowed)."""
    if ms is None:
        return None
    if isinstance(ms, str):
        ms = resolve(ms, role="target")
    if ms.provider == "mock":
        return None
    reg = config.load_yaml("model_registry.yaml").get("models") or {}
    for label in (ms.label(), ms.rerouted_from):
        if not label:
            continue
        for mid, m in reg.items():
            if label in ((m or {}).get("endpoints") or []):
                return mid
    return None
