"""Minimal OpenAI-compatible chat client (stdlib only) for the grader, the stop classifier and the checks.

Where a call goes is the role's endpoint (ib_providers.resolve: provider, base URL, key and the provider's id of the
pinned model; any provider, see ib_providers). Environment (passed through ``[verifier.env]`` in task.toml):
  SAI_* / provider keys    the providers of the roles (ib_providers)
  IB_JUDGE_MODEL           another grader model (not an index result)
  IB_JUDGE_FALLBACK_MODEL  optional; the judge switches to it once when its call fails with HTTP status 400 or 403,
                           or its reply ends with finish_reason content_filter (incident-bench ib.judge: the
                           status field and the finish-reason enum, never error text)
"""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.request

import ib_providers


class LLMError(Exception):
    """A failed call. `status` is the HTTP status when the endpoint answered with one (structure, never text)."""

    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


FALLBACK_STATUSES = (400, 403)   # incident-bench ib.judge._FALLBACK_STATUSES

def chat(model: str, prompt: str, *, role: str = "grader", timeout: float = 180.0,
         max_tokens: int | None = None) -> dict:
    """One user-turn completion of a pinned model for a role. Returns {"text", "finish_reason", "usage", "model"}.
    Raises LLMError for a failed call, ib_providers.ProviderError when the role is not configured to serve it."""
    ep = ib_providers.resolve(role, model)
    base, key = ep.base_url, ep.api_key
    body: dict = {"model": ep.model_id, "messages": [{"role": "user", "content": prompt}]}
    if "openrouter.ai" in base:
        body["usage"] = {"include": True}  # OpenRouter returns the request cost in usage.cost
    if max_tokens:
        body["max_tokens"] = max_tokens
    req = urllib.request.Request(
        base + "/chat/completions", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "X-Title": "sai-incident-index-harbor-verifier"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:600]
        raise LLMError(f"HTTP {e.code}: {detail}", status=e.code) from e
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException, json.JSONDecodeError) as e:
        # HTTPException covers IncompleteRead (a dropped chunked response): retryable, never a verifier crash
        raise LLMError(f"{type(e).__name__}: {e}") from e
    if "error" in d and not d.get("choices"):
        raise LLMError(f"provider error: {json.dumps(d['error'])[:600]}")
    choices = d.get("choices") or []
    if not choices:
        raise LLMError(f"no choices in response: {json.dumps(d)[:400]}")
    ch = choices[0]
    finish = ch.get("finish_reason") or ch.get("native_finish_reason")
    text = (ch.get("message") or {}).get("content") or ""
    return {"text": text, "finish_reason": finish, "usage": d.get("usage") or {}, "model": d.get("model") or model}


def chat_with_retries(model: str, prompt: str, *, retries: int = 2, fallback: str | None = None,
                      validate=None, role: str = "grader", fallback_role: str | None = None) -> dict:
    """Call ``chat`` with retries. ``validate(text)`` may raise ValueError to force a retry (unparseable output).

    Returns {"ok", "text", "parsed", "model", "error", "usage": [...]}.
    """
    used, err, usage, text = model, None, [], ""
    for attempt in range(retries + 1):
        try:
            out = chat(used, prompt, role=role if used == model else (fallback_role or role))
            usage.append(out["usage"])
            text = out["text"]
            if out.get("finish_reason") == "content_filter" and fallback and used != fallback:
                err, used = "content_filter stop on judge; switched to fallback", fallback
                continue
            parsed = validate(text) if validate else text
            return {"ok": True, "text": text, "parsed": parsed, "model": out["model"], "error": None, "usage": usage}
        except ValueError as e:
            err = f"parse: {e}"
        except LLMError as e:
            err = str(e)
            if e.status in FALLBACK_STATUSES and fallback and used != fallback:
                used = fallback
                continue
            if attempt == retries:
                break
            time.sleep(min(30, 3 * (attempt + 1)))
    return {"ok": False, "text": text, "parsed": None, "model": used, "error": err, "usage": usage}


def usage_cost(usages: list[dict]) -> float:
    return round(sum(float(u.get("cost") or 0) for u in usages if isinstance(u, dict)), 6)
