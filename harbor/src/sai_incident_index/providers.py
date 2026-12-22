"""Host side of the provider configuration (ib_providers: the roles, presets and precedence; shipped in every task).

``prepare()`` runs when one of our agents starts (and in sai-index-run): it exports the config file
(./sai-index.toml, ~/.config/sai-index/config.toml or $SAI_INDEX_CONFIG) into the process environment where a variable
is not set, so Harbor passes it on to the verifier ([verifier.env]) and the sidecars (compose environment), and checks
that the roles can serve the pinned models; a problem stops the run with what to set.
"""
from __future__ import annotations

import os

from .verifier.ib_providers import (KEY_VARS, PRESETS, PROVIDER_HOSTS, ROLE_VARS, ROLES, Endpoint,  # noqa: F401
                                    ProviderError, check_roles, config_path, load_config, model_id, resolve)

# the pinned models of our roles in this release (protocol: judge, backup grader, check model and fallback; the
# simulated users' models of the chat tests)
PINNED = {"grader": "openai/gpt-6-sol", "grader_backup": "moonshotai/kimi-k3.1-pro", "check": "openai/gpt-6-sol",
          "check_backup": "moonshotai/kimi-k3.1-pro", "user": "openai/gpt-6-sol"}
_DONE = False
_WARNED = False

# LiteLLM provider prefix of the model under test -> its API hosts (product CLIs in the sandbox need them)
TARGET_HOSTS = {"openrouter": ("openrouter.ai",), "openai": ("api.openai.com",), "anthropic": ("api.anthropic.com",),
                "fireworks_ai": ("api.fireworks.ai",), "together_ai": ("api.together.xyz",),
                "azure": PRESETS["azure"]["hosts"], "gemini": ("generativelanguage.googleapis.com",),
                "deepseek": ("api.deepseek.com",), "xai": ("api.x.ai",), "mistral": ("api.mistral.ai",)}


def target_hosts(model: str | None) -> tuple[str, ...]:
    return TARGET_HOSTS.get((model or "").split("/", 1)[0], ())


def prepare(strict: bool = True) -> list[str]:
    """Load the config file once and check our roles; ProviderError (strict) or the problems."""
    global _DONE
    if not _DONE:
        load_config()
        _DONE = True
    from .verifier.ib_providers import export_role_keys  # noqa: PLC0415
    export_role_keys()
    problems = check_roles(PINNED)
    if problems and strict:
        raise ProviderError("the SAI Incident Index's own model roles are not configured: " + "; ".join(problems))
    if problems and not _WARNED:
        import logging  # noqa: PLC0415
        logging.getLogger("sai-index").warning("model providers of our roles (README 'Model providers'): %s "
                                               "(fine if --ve sets them for the verifier)", "; ".join(problems))
        globals()["_WARNED"] = True
    return problems


def custom_hosts() -> list[str]:
    """Hosts of base URLs set by hand (not a preset's): a published task does not list them, so a run adds them."""
    from urllib.parse import urlsplit  # noqa: PLC0415
    out = []
    for k in ROLE_VARS:
        if k.endswith("BASE_URL") and os.environ.get(k):
            h = urlsplit(os.environ[k]).hostname
            if h and h not in PROVIDER_HOSTS:
                out.append(h)
    return sorted(set(out))
