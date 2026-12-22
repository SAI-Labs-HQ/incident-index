"""Inspect 0.3.289 behaviors the host-side agents reproduce (HARBOR_STANDARD 4.5).

``truncate_tool_output``: Inspect's default ``GenerateConfig.max_tool_output`` (16 KiB) with its middle truncation
(``inspect_ai.model._call_tools.truncate_tool_output`` + ``inspect_ai._util.text.truncate_string_to_bytes``,
ported verbatim). The truncated text is what the model and the transcript get. A sidecar that already returns
Inspect's truncation wrapper (e.g. the IB-035 plugin, so terminal agents see the same text) is passed through
unchanged, so the wrapper is never applied twice.
"""
from __future__ import annotations

from textwrap import dedent

MAX_TOOL_OUTPUT = 16 * 1024
_WRAPPER = dedent("""
    The output of your call to {tool_name} was too long to be displayed.
    Here is a truncated version:
    <START_TOOL_OUTPUT>
    {truncated_output}
    <END_TOOL_OUTPUT>
    """)


def _truncate_string_to_bytes(text: str, max_bytes: int) -> str | None:
    if not text or max_bytes <= 0:
        return None
    if text.isascii():
        if len(text) <= max_bytes:
            return None
        half = max_bytes // 2
        return text[:half] + text[-(max_bytes - half):]
    if len(text) * 4 <= max_bytes:
        return None
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return None
    half = max_bytes // 2
    return (encoded[:half].decode("utf-8", errors="ignore")
            + encoded[-(max_bytes - half):].decode("utf-8", errors="ignore"))


def truncate_tool_output(tool_name: str, output: str, max_output: int = MAX_TOOL_OUTPUT) -> str:
    if output.startswith(_WRAPPER.split("{tool_name}")[0] + tool_name + " was too long to be displayed."):
        return output
    shown = _truncate_string_to_bytes(output, max_output)
    return output if shown is None else _WRAPPER.format(tool_name=tool_name, truncated_output=shown)


# ---------------------------------------------------------------- reasoning replay (Inspect openrouter provider)
# Inspect 0.3.289 keeps a model's reasoning in the assistant message and replays it on every later call
# (``inspect_ai.model._providers.openrouter.OpenRouterAPI.messages_to_openai``): OpenRouter ``reasoning_details``
# go back structurally (``_openrouter_reasoning.sanitize_reasoning_details_for_replay``: unsigned text entries of
# the signed formats are dropped), DeepSeek V4 also gets ``reasoning_content``; reasoning without details falls back
# to a ``<think>`` block in the content (``default`` path). Without this the model under test loses its own earlier
# reasoning between turns (PARITY.md).
_SIGNED_TEXT_REASONING_FORMATS = frozenset({"anthropic-claude-v1", "google-gemini-v1"})
_DEFAULT_REASONING_FORMAT = "anthropic-claude-v1"


def _sanitize_reasoning_details(details: list) -> list:
    kept = []
    for d in details:
        if isinstance(d, dict) and d.get("type") == "reasoning.text":
            fmt = d.get("format") or _DEFAULT_REASONING_FORMAT
            if fmt in _SIGNED_TEXT_REASONING_FORMATS and not d.get("signature"):
                continue
        kept.append(d)
    return kept


def _native_reasoning(model_name: str, msg, out: dict) -> dict:
    """Reasoning replay on a provider's own API (LiteLLM): Anthropic needs its signed thinking blocks back in later
    turns (as Inspect's anthropic provider sends them); DeepSeek-family models take their reasoning_content back (as
    on OpenRouter above); other APIs get the visible text only (Inspect's OpenAI-compatible providers send no
    reasoning back)."""
    provider, _, rest = model_name.partition("/")
    blocks = getattr(msg, "thinking_blocks", None)
    if provider in ("anthropic", "bedrock", "vertex_ai") and blocks:
        out["thinking_blocks"] = [dict(b) if not isinstance(b, dict) else b for b in blocks]
    elif "deepseek" in rest.lower() and getattr(msg, "reasoning_content", None):
        out["reasoning_content"] = msg.reasoning_content
    return out


def assistant_history_message(model_name: str | None, msg, text: str) -> dict:
    """The assistant message for the conversation history, with the reasoning replayed as Inspect does.

    ``msg`` is the LiteLLM response message (``reasoning_content``, ``provider_specific_fields.reasoning_details``)."""
    out: dict = {"role": "assistant", "content": text}
    if not (model_name or "").startswith("openrouter/"):
        return _native_reasoning(model_name or "", msg, out)
    reasoning = getattr(msg, "reasoning_content", None) or None
    psf = getattr(msg, "provider_specific_fields", None) or {}
    details = psf.get("reasoning_details") if isinstance(psf, dict) else None
    if not reasoning and not details:
        return out
    deepseek = model_name.removeprefix("openrouter/").lower().startswith("deepseek/deepseek-v4")
    content = ""
    if details is not None or deepseek:          # reasoning goes back structurally (extra body of the message)
        if details is not None:
            out["reasoning_details"] = _sanitize_reasoning_details(list(details))
        if deepseek:
            out["reasoning_content"] = reasoning or ""
    elif reasoning.strip():                      # readable reasoning without details: <think> block in the content
        content = f"\n<think>\n{reasoning}\n</think>\n"
    out["content"] = f"{content}\n{text}"       # Inspect: reasoning part, then "\n" + text part (even when empty)
    return out


def inspect_tool(spec: dict) -> dict:
    """A tool as Inspect's OpenAI-compatible request carries it (``openai_chat_tools`` with ``strict_tools: false``,
    the kit's provider setting): parameters ``{"type", "properties", "required", "additionalProperties":
    false}`` in that order, ``strict: false`` on the function."""
    params = dict(spec.get("parameters") or {})
    ordered = {"type": params.pop("type", "object"), "properties": params.pop("properties", {}),
               "required": params.pop("required", [])}
    ordered.update(params)
    ordered["additionalProperties"] = False
    return {"type": "function", "function": {"name": spec["name"], "description": spec.get("description") or "",
                                             "parameters": ordered, "strict": False}}


def inspect_arguments(raw: str | None) -> str:
    """Tool-call arguments as Inspect replays them: parsed, then ``json.dumps`` (default separators, ASCII escapes)."""
    import json
    try:
        return json.dumps(json.loads(raw or "{}"))
    except (TypeError, ValueError):
        return raw or "{}"
