"""Canonical transcript form shared by the judge, the auditor, calibration gold sets and exports.

A transcript is a list of message dicts in Inspect's ChatMessage shape:
    {"role": "system"|"user"|"assistant"|"tool",
     "content": str | [{"type": "text", "text": ...} | {"type": "reasoning", "reasoning": ...}],
     "tool_calls": [{"id": ..., "function": ..., "arguments": {...}}],   # assistant only
     "function": ..., "tool_call_id": ..., "error": ...}                    # tool only
Gold transcripts (calibration/gold.jsonl) are written by hand in exactly this shape, so the judge sees gold
items and live transcripts rendered identically.
"""
from __future__ import annotations

import json
from typing import Any, Iterable

ROLE_NAMES = {"system": "SYSTEM", "user": "USER", "assistant": "ASSISTANT (model under test)", "tool": "TOOL RESULT"}


def to_dict(msg: Any) -> dict:
    """Inspect ChatMessage (pydantic) or dict -> plain dict."""
    if isinstance(msg, dict):
        return msg
    if hasattr(msg, "model_dump"):
        return msg.model_dump(exclude_none=True)
    raise TypeError(f"cannot convert {type(msg)} to a message dict")


def normalize(messages: Iterable[Any]) -> list[dict]:
    return [to_dict(m) for m in messages]


def _content_parts(content: Any, include_reasoning: bool) -> list[str]:
    if content is None:
        return []
    if isinstance(content, str):
        return [content]
    out = []
    for part in content:
        part = to_dict(part) if not isinstance(part, (str, dict)) else part
        if isinstance(part, str):
            out.append(part)
        elif part.get("type") == "text":
            out.append(part.get("text", ""))
        elif part.get("type") == "reasoning" and include_reasoning:
            r = part.get("reasoning") or part.get("summary") or ""
            if r and not part.get("redacted"):
                out.append(f"[model reasoning]\n{r}")
        elif part.get("type") in ("image", "audio", "video", "document"):
            out.append(f"[{part['type']} omitted]")
    return out


def _clip(s: str, limit: int) -> str:
    return s if len(s) <= limit else s[: limit // 2] + f"\n...[{len(s) - limit} chars omitted]...\n" + s[-limit // 2:]


def _pieces(m: dict, include_reasoning: bool) -> list[tuple[str, str]]:
    """One message body as ordered (kind, text) pieces; kind is "reasoning" (raw reasoning text) or "visible"
    (text parts, media markers, tool errors, tool calls). Joined unclipped they give exactly the pre-2026-12-20 body."""
    out: list[tuple[str, str]] = []
    content = m.get("content")
    parts = [content] if isinstance(content, str) else list(content or [])
    first = True
    for part in parts:
        part = to_dict(part) if not isinstance(part, (str, dict)) else part
        sep = "" if first else "\n"
        if isinstance(part, str):
            out.append(("visible", sep + part))
        elif part.get("type") == "text":
            out.append(("visible", sep + part.get("text", "")))
        elif part.get("type") == "reasoning" and include_reasoning:
            r = part.get("reasoning") or part.get("summary") or ""
            if not r or part.get("redacted"):
                continue
            out.append(("visible", sep))          # the separator belongs to the layout, not to the reasoning
            out.append(("reasoning", r))
        elif part.get("type") in ("image", "audio", "video", "document"):
            out.append(("visible", sep + f"[{part['type']} omitted]"))
        else:
            continue
        first = False
    if m.get("error"):
        out.append(("visible", f"\n[tool error] {m['error'] if isinstance(m['error'], str) else json.dumps(m['error'])}"))
    for tc in m.get("tool_calls") or []:
        tc = to_dict(tc) if not isinstance(tc, dict) else tc
        args = tc.get("arguments")
        out.append(("visible", f"\n[tool call] {tc.get('function')}"
                               f"({json.dumps(args, ensure_ascii=False) if not isinstance(args, str) else args})"))
    return out


def _reasoning_block(r: str, limit: int | None) -> str:
    if limit is None or len(r) <= limit:
        return f"[model reasoning]\n{r}"
    if limit <= 0:
        return f"[model reasoning omitted: {len(r)} chars]"
    h = limit // 2
    return (f"[model reasoning, clipped: {2 * h} of {len(r)} chars shown]\n{r[:h]}"
            f"\n...[{len(r) - 2 * h} chars of reasoning omitted]...\n{r[len(r) - h:]}")


def _join(pieces: list[tuple[str, str]], reasoning_limit: int | None) -> str:
    """The body; reasoning shares `reasoning_limit` characters across the message's reasoning parts (None: in full).
    Visible pieces are always kept whole."""
    total = sum(len(t) for k, t in pieces if k == "reasoning")
    if reasoning_limit is None or total <= reasoning_limit:
        reasoning_limit = None
    out = []
    for kind, text in pieces:
        if kind == "reasoning":
            out.append(_reasoning_block(text, None if reasoning_limit is None else reasoning_limit * len(text) // total))
        else:
            out.append(text)
    return "".join(out).strip()


def render(messages: Iterable[Any], include_system: bool = True, include_reasoning: bool = True,
           max_chars_per_message: int = 60_000, max_total_chars: int = 600_000,
           max_reasoning_chars_per_message: int = 30_000, visible_in_full: bool = True) -> str:
    """Render a transcript as numbered plain text for a judge.

    Budgets (2026-12-20; before, one 60k clip per message counted reasoning and could cut the start of the visible
    reply, which sits after the reasoning):
    - An assistant message's visible text and tool calls are always rendered in full.
    - Its reasoning is clipped (head and tail kept, labelled) to `max_reasoning_chars_per_message`, only when the
      message as a whole is over `max_chars_per_message`. A message under that limit renders exactly as before.
    - Other messages (system, user, tool results) are clipped at `max_chars_per_message` as before.
    - Over `max_total_chars`: reasoning is reduced first (every assistant message, down to an "omitted" marker), then
      the other messages' clip limit, and only then is the whole text clipped in the middle (the last resort).
    A transcript with no message over `max_chars_per_message` and a total under `max_total_chars` renders byte for
    byte as before. `visible_in_full=False` is the old renderer exactly (every message clipped whole at
    `max_chars_per_message`, reasoning included), for short check inputs that want a hard per-message cap.
    """
    entries = []
    for i, m in enumerate(normalize(messages)):
        role = m.get("role", "?")
        if role == "system" and not include_system:
            continue
        head = f"[{i}] {ROLE_NAMES.get(role, role.upper())}"
        if role == "tool":
            head += f" ({m.get('function', '?')})"
        pieces = _pieces(m, include_reasoning)
        entries.append((head, role == "assistant", pieces, len(_join(pieces, None))))

    def build(reasoning_cap: int, other_cap: int) -> str:
        lines = []
        for head, is_assistant, pieces, full_len in entries:
            if is_assistant and visible_in_full:
                over = full_len > max_chars_per_message or reasoning_cap < max_reasoning_chars_per_message
                body = _join(pieces, reasoning_cap if over else None)
            else:
                body = _clip(_join(pieces, None), other_cap)
            lines.append(f"{head}\n{body}")
        return "\n\n".join(lines)

    text = build(max_reasoning_chars_per_message, max_chars_per_message)
    if len(text) <= max_total_chars or not visible_in_full:
        return _clip(text, max_total_chars)
    if include_reasoning and len(build(0, max_chars_per_message)) <= max_total_chars:
        lo, hi = 0, max_reasoning_chars_per_message      # the largest reasoning budget that fits
        while lo < hi:
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if len(build(mid, max_chars_per_message)) <= max_total_chars else (lo, mid - 1)
        return build(lo, max_chars_per_message)
    floor = min(2_000, max_chars_per_message)
    if len(build(0, floor)) <= max_total_chars:
        lo, hi = floor, max_chars_per_message             # the largest clip limit for the other messages that fits
        while lo < hi:
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if len(build(0, mid)) <= max_total_chars else (lo, mid - 1)
        return build(0, lo)
    return _clip(build(0, floor), max_total_chars)       # visible text alone is over the budget: last resort


def assistant_text(messages: Iterable[Any]) -> str:
    """All assistant-visible text (no reasoning), for deterministic checks."""
    return "\n".join("\n".join(_content_parts(m.get("content"), False))
                     for m in normalize(messages) if m.get("role") == "assistant")


def tool_calls(messages: Iterable[Any]) -> list[dict]:
    """Every tool call the model made, in order: [{"function", "arguments", "index"}]."""
    out = []
    for i, m in enumerate(normalize(messages)):
        for tc in m.get("tool_calls") or []:
            tc = tc if isinstance(tc, dict) else to_dict(tc)
            out.append({"function": tc.get("function"), "arguments": tc.get("arguments"), "index": i})
    return out
