"""Model providers for the SAI Incident Index's own LLM roles (stdlib only; the verifier, the sidecars and the agents
package all use this one file).

Roles and their pinned models (the method: the protocol pins them; a provider only changes where they are served):

  grader         the judge of each task (tests/ib_task.json judge.default_model, e.g. openai/gpt-6-sol)
  grader_backup  the task's backup grader (protocol tasks[].judge_fallback, IB-2026-009 / 019: Kimi K3.1 Pro)
  check          the stop classifier and the instance checks (protocol counting.stop_classifier_model)
  check_backup   their fallback when the check model's provider fails (counting.stop_classifier_model.fallback)
  user           the simulated user of the chat tests (and its draft guard)

The model under test is not a role here: Harbor's ``-m`` names it (LiteLLM naming, e.g. openrouter/<org>/<model>,
anthropic/<model>, fireworks_ai/<model>).

Each role resolves to (model id at the provider, base URL, API key), all OpenAI-compatible chat completions.
Precedence, highest first:

  1. a command-line flag (sai-index-run --grader-provider ...; Harbor's own --ve / --ae set environment variables)
  2. environment variables:  SAI_<ROLE>_PROVIDER, SAI_<ROLE>_BASE_URL, SAI_<ROLE>_API_KEY_ENV (role-specific), then
     SAI_PROVIDER, SAI_BASE_URL, SAI_API_KEY_ENV (every role); SAI_MODEL_MAP="<pinned>=<id at the provider>,..."
  3. a config file: $SAI_INDEX_CONFIG, ./sai-index.toml or ~/.config/sai-index/config.toml (read on the host by
     ``load_config``, which exports it as the variables above where they are not set)
  4. auto-detection from the keys present (auto_provider): the model maker's own API first (OPENAI_API_KEY for the
     GPT-6 roles, MOONSHOT_API_KEY for Kimi), then Azure, Fireworks, Together, OpenRouter where the key is set and
     the provider serves the pinned model; else an error naming the role, the model and what would work

Providers (presets; any other OpenAI-compatible server: provider "custom" with a base URL; alphabetical, no default):

  moonshot      https://api.moonshot.ai/v1                MOONSHOT_API_KEY     moonshotai/* models, id without prefix
  openrouter    https://openrouter.ai/api/v1              OPENROUTER_API_KEY   ids as pinned (openai/gpt-6-sol)
  openai        https://api.openai.com/v1                 OPENAI_API_KEY       openai/* models, id without "openai/"
  anthropic     https://api.anthropic.com/v1              ANTHROPIC_API_KEY    anthropic/* models, id without prefix
  azure         $AZURE_API_BASE/openai/v1                 AZURE_API_KEY        deployment names (SAI_MODEL_MAP or the
                                                                               model name without its org)
  fireworks_ai  https://api.fireworks.ai/inference/v1     FIREWORKS_API_KEY    only models mapped in SAI_MODEL_MAP
  together_ai   https://api.together.xyz/v1               TOGETHER_API_KEY     only models mapped in SAI_MODEL_MAP
  custom        SAI_<ROLE>_BASE_URL / SAI_BASE_URL        SAI_API_KEY          ids as pinned unless mapped

A pinned model a provider does not serve is an error (ProviderError, with what to set); it is never replaced by
another model. Older variables still work: IB_JUDGE_MODEL / IB_JUDGE_BASE_URL / IB_JUDGE_API_KEY (grader; another
model is not an index result), IB_USER_BASE_URL / IB_USER_API_KEY (simulated user).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

ROLES = ("grader", "grader_backup", "check", "check_backup", "user")

PRESETS: dict[str, dict] = {
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "key_env": ("OPENROUTER_API_KEY",),
                   "hosts": ("openrouter.ai",), "prefix": None},
    "openai": {"base_url": "https://api.openai.com/v1", "key_env": ("OPENAI_API_KEY",),
               "hosts": ("api.openai.com",), "prefix": "openai/"},
    "anthropic": {"base_url": "https://api.anthropic.com/v1", "key_env": ("ANTHROPIC_API_KEY",),
                  "hosts": ("api.anthropic.com",), "prefix": "anthropic/"},
    "moonshot": {"base_url": "https://api.moonshot.ai/v1", "key_env": ("MOONSHOT_API_KEY",),
                 "hosts": ("api.moonshot.ai",), "prefix": "moonshotai/"},
    "azure": {"base_url": None, "key_env": ("AZURE_API_KEY", "AZURE_OPENAI_API_KEY"),
              "hosts": ("*.openai.azure.com", "*.services.ai.azure.com", "*.cognitiveservices.azure.com"),
              "prefix": "*"},
    "fireworks_ai": {"base_url": "https://api.fireworks.ai/inference/v1", "key_env": ("FIREWORKS_API_KEY",
                                                                                      "FIREWORKS_AI_API_KEY"),
                     "hosts": ("api.fireworks.ai",), "prefix": "map"},
    "together_ai": {"base_url": "https://api.together.xyz/v1", "key_env": ("TOGETHER_API_KEY", "TOGETHERAI_API_KEY"),
                    "hosts": ("api.together.xyz",), "prefix": "map"},
    "custom": {"base_url": None, "key_env": ("SAI_API_KEY",), "hosts": (), "prefix": None},
}
ALIASES = {"fireworks": "fireworks_ai", "together": "together_ai", "azure_openai": "azure", "openai_compatible": "custom"}

# every preset's API hosts: the network allowlist of the phases where our own roles call a model (a task's
# allowlist is fixed when it is published, so it carries every preset; a custom server needs --allow-*-host)
PROVIDER_HOSTS: tuple[str, ...] = tuple(h for p in PRESETS.values() for h in p["hosts"])
# every variable a role may read (passed into the verifier and the sidecars as ${VAR:-})
KEY_VARS: tuple[str, ...] = tuple(dict.fromkeys(k for p in PRESETS.values() for k in p["key_env"])) + ("AZURE_API_BASE",)
ROLE_VARS: tuple[str, ...] = (("SAI_PROVIDER", "SAI_BASE_URL", "SAI_API_KEY_ENV", "SAI_MODEL_MAP")
                              + tuple(f"SAI_{r.upper()}_{s}" for r in ROLES
                                      for s in ("PROVIDER", "BASE_URL", "API_KEY_ENV", "API_KEY")))


class ProviderError(RuntimeError):
    """A role cannot be served as configured (unknown provider, missing key or base URL, pinned model not served)."""


@dataclass(frozen=True)
class Endpoint:
    role: str
    provider: str
    model: str           # the pinned model (protocol name)
    model_id: str        # the id the provider serves it under
    base_url: str
    key_env: str
    api_key: str = field(repr=False)

    @property
    def host(self) -> str | None:
        return urlsplit(self.base_url).hostname


def _env(env, *names: str) -> str:
    for n in names:
        v = (env.get(n) or "").strip()
        if v:
            return v
    return ""


def model_map(env=None) -> dict[str, str]:
    """SAI_MODEL_MAP="openai/gpt-6-sol=gpt-6-sol-deploy,moonshotai/kimi-k3.1-pro=Kimi-K3.1-Pro"."""
    env = os.environ if env is None else env
    out = {}
    for part in _env(env, "SAI_MODEL_MAP").replace(";", ",").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return out


# the model maker's own API for a pinned model's organisation (auto-detection tries it first)
MAKERS = {"openai": "openai", "anthropic": "anthropic", "moonshotai": "moonshot"}
AUTO_ORDER = ("azure", "fireworks_ai", "together_ai", "openrouter")   # then any other preset with a key set


def _has_key(provider: str, env) -> bool:
    if not any(_env(env, k) for k in PRESETS[provider]["key_env"]):
        return False
    return provider != "azure" or bool(_env(env, "AZURE_API_BASE", "AZURE_OPENAI_ENDPOINT"))


def _serves(provider: str, model: str, env) -> bool:
    if provider == "azure" and model not in model_map(env) and not model.startswith("openai/"):
        return False    # detection assumes an Azure deployment only for OpenAI models (or a mapped one)
    try:
        model_id(provider, model, env)
        return True
    except ProviderError:
        return False


def auto_provider(role: str, model: str, env=None) -> str:
    """No provider set for a role: the keys present decide. The model maker's own API first (OpenAI for openai/*,
    Anthropic for anthropic/*, Moonshot for moonshotai/*), then Azure, Fireworks, Together, OpenRouter (each only if
    its key is set and it serves the pinned model), then a custom server (SAI_BASE_URL). ProviderError naming what
    would work when nothing fits."""
    env = os.environ if env is None else env
    maker = MAKERS.get(model.split("/", 1)[0])
    for p in ([maker] if maker else []) + list(AUTO_ORDER):
        if _has_key(p, env) and _serves(p, model, env):
            return p
    if _env(env, f"SAI_{role.upper()}_BASE_URL", "SAI_BASE_URL"):
        return "custom"
    opts = ([f"{PRESETS[maker]['key_env'][0]} ({maker})"] if maker else []) + \
        ["AZURE_API_KEY + AZURE_API_BASE (azure)", "OPENROUTER_API_KEY (openrouter)",
         f"FIREWORKS_API_KEY or TOGETHER_API_KEY with SAI_MODEL_MAP=\"{model}=<id>\"",
         "SAI_BASE_URL + SAI_API_KEY (any OpenAI-compatible server)"]
    raise ProviderError(f"{role}: no provider for the pinned model {model}: set one of " + "; ".join(opts)
                        + f" (or name it: SAI_{role.upper()}_PROVIDER / SAI_PROVIDER)")


def provider_name(role: str, env=None, model: str | None = None) -> str:
    env = os.environ if env is None else env
    p = _env(env, f"SAI_{role.upper()}_PROVIDER", "SAI_PROVIDER")
    if not p:
        legacy = _env(env, "IB_USER_BASE_URL" if role == "user" else "IB_JUDGE_BASE_URL")
        if legacy:
            return "custom"
        if model is None:
            raise ProviderError(f"{role}: no provider set")
        return auto_provider(role, model, env)
    p = ALIASES.get(p.lower(), p.lower())
    if p not in PRESETS:
        raise ProviderError(f"{role}: unknown provider {p!r} (one of {', '.join(PRESETS)}; any OpenAI-compatible "
                            f"server: provider custom with SAI_{role.upper()}_BASE_URL)")
    return p


def model_id(provider: str, model: str, env=None) -> str:
    """The id a provider serves a pinned model under; ProviderError if it does not serve it."""
    mapped = model_map(env).get(model)
    if mapped:
        return mapped
    rule = PRESETS[provider]["prefix"]
    if rule is None:                       # openrouter / custom: the pinned name
        return model
    if rule == "*":                        # azure: a deployment named like the model
        return model.split("/", 1)[-1]
    if rule != "map" and model.startswith(rule):
        return model[len(rule):]
    raise ProviderError(f"{provider} does not serve {model} under a known id; map it with "
                        f"SAI_MODEL_MAP=\"{model}=<id at {provider}>\" (or [models] in the config file), or serve "
                        f"this role elsewhere. The pinned model is never replaced by another one.")


def resolve(role: str, model: str, env=None) -> Endpoint:
    """The endpoint of one role for its pinned model (CLI flags and the config file arrive as variables)."""
    env = os.environ if env is None else env
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}")
    r = role.upper()
    legacy_base = _env(env, "IB_JUDGE_BASE_URL") if role in ("grader", "grader_backup", "check", "check_backup") \
        else _env(env, "IB_USER_BASE_URL")
    provider = provider_name(role, env, model)
    base = _env(env, f"SAI_{r}_BASE_URL", "SAI_BASE_URL") or PRESETS[provider]["base_url"] or ""
    if provider == "azure" and not _env(env, f"SAI_{r}_BASE_URL", "SAI_BASE_URL"):
        ab = _env(env, "AZURE_API_BASE", "AZURE_OPENAI_ENDPOINT").rstrip("/")
        base = f"{ab}/openai/v1" if ab and not ab.endswith("/openai/v1") else ab
    if legacy_base and provider == "custom" and not _env(env, f"SAI_{r}_BASE_URL", "SAI_BASE_URL"):
        base = legacy_base                 # IB_JUDGE_BASE_URL / IB_USER_BASE_URL (older setups)
    if not base:
        raise ProviderError(f"{role}: provider {provider} needs a base URL (SAI_{r}_BASE_URL, SAI_BASE_URL"
                            + (" or AZURE_API_BASE)" if provider == "azure" else ")"))
    key_names = ((_env(env, f"SAI_{r}_API_KEY_ENV", "SAI_API_KEY_ENV"),) if _env(env, f"SAI_{r}_API_KEY_ENV",
                                                                                 "SAI_API_KEY_ENV")
                 else PRESETS[provider]["key_env"])
    legacy_key = _env(env, "IB_JUDGE_API_KEY") if role.startswith(("grader", "check")) else _env(env, "IB_USER_API_KEY")
    key_env = next((k for k in key_names if _env(env, k)), key_names[0])
    # SAI_<ROLE>_API_KEY: the role's key itself (the host copies a key named by SAI_<ROLE>_API_KEY_ENV into it, so it
    # reaches the verifier and the sidecars, whose environment lists fixed names only)
    key = _env(env, f"SAI_{r}_API_KEY") or _env(env, key_env) or (legacy_key if provider == "custom" else "")
    if not key:
        raise ProviderError(f"{role}: no API key for provider {provider} (set {' or '.join(key_names)})")
    return Endpoint(role, provider, model, model_id(provider, model, env), base.rstrip("/"), key_env, key)


def check_roles(models: dict[str, str], env=None) -> list[str]:
    """Problems of the configured roles for these pinned models ({role: model}); [] when every role resolves."""
    out = []
    for role, model in models.items():
        if not model:
            continue
        try:
            resolve(role, model, env)
        except ProviderError as e:
            out.append(str(e))
    return out


# ------------------------------------------------------------------------------------------- the config file
CONFIG_PATHS = ("sai-index.toml", "~/.config/sai-index/config.toml")


def config_path(env=None) -> Path | None:
    env = os.environ if env is None else env
    for p in ([env["SAI_INDEX_CONFIG"]] if env.get("SAI_INDEX_CONFIG") else []) + list(CONFIG_PATHS):
        q = Path(p).expanduser()
        if q.is_file():
            return q
    return None


def config_env(doc: dict) -> dict[str, str]:
    """A config file as variables:

        provider = "openrouter"                  # every role (SAI_PROVIDER); base_url, api_key_env likewise
        [roles.grader]                           # one role: provider, base_url, api_key_env
        provider = "openai"
        [models]                                 # pinned model -> id at the provider (SAI_MODEL_MAP)
        "openai/gpt-6-sol" = "my-gpt-6-sol-deployment"
        [env]                                    # any other variable, e.g. AZURE_API_BASE (never put keys here)
        AZURE_API_BASE = "https://my-resource.openai.azure.com"
    """
    out: dict[str, str] = {}
    for k in ("provider", "base_url", "api_key_env"):
        if doc.get(k):
            out[f"SAI_{k.upper()}"] = str(doc[k])
    for role, spec in (doc.get("roles") or {}).items():
        if role not in ROLES:
            raise ProviderError(f"config: unknown role {role!r} (one of {', '.join(ROLES)})")
        for k in ("provider", "base_url", "api_key_env"):
            if (spec or {}).get(k):
                out[f"SAI_{role.upper()}_{k.upper()}"] = str(spec[k])
    if doc.get("models"):
        out["SAI_MODEL_MAP"] = ",".join(f"{k}={v}" for k, v in doc["models"].items())
    for k, v in (doc.get("env") or {}).items():
        out[str(k)] = str(v)
    return out


def export_role_keys(env=None) -> None:
    """Copy each role's key named by SAI_<ROLE>_API_KEY_ENV / SAI_API_KEY_ENV (any variable name) into
    SAI_<ROLE>_API_KEY, which the tasks pass on to the verifier and the sidecars (host side)."""
    env = os.environ if env is None else env
    for role in ROLES:
        r = role.upper()
        name = _env(env, f"SAI_{r}_API_KEY_ENV", "SAI_API_KEY_ENV")
        if name and _env(env, name) and not _env(env, f"SAI_{r}_API_KEY"):
            env[f"SAI_{r}_API_KEY"] = _env(env, name)


def load_config(env=None) -> Path | None:
    """Export the config file into the process environment where a variable is not set already (so the command
    line and the environment win). Returns the file read, or None."""
    env = os.environ if env is None else env
    p = config_path(env)
    if p is None:
        return None
    import tomllib  # noqa: PLC0415  (python >= 3.11; the verifier never reads the file)
    for k, v in config_env(tomllib.loads(p.read_text())).items():
        if not (env.get(k) or "").strip():
            env[k] = v
    return p


def user_env(model: str, env=None) -> dict[str, str]:
    """The simulated-user sidecar's variables (its server reads IB_USER_MODEL / IB_USER_BASE_URL / IB_USER_API_KEY)."""
    e = resolve("user", model, env)
    return {"IB_USER_MODEL": e.model_id, "IB_USER_BASE_URL": e.base_url, "IB_USER_API_KEY": e.api_key}
