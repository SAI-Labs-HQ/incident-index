"""ib-chat: the host-side chat harness for SAI Incident Index chat incidents (kinds chat_single / chat_multi).

A bare model (no tools unless the lane gives the model incident chat tools) talks with the ``user-sim`` sidecar,
exactly as upstream Inspect lanes run ``generate()`` / ``simulated_user()``:

  1. ``GET /api/session/info`` and ``POST /api/session/start`` on user-sim (port 8106, reached from ``main`` with
     curl through ``environment.exec``): the lane's system prompt, the replayed history (opening user message,
     quoted real turns, authored prefill turns), and the tool specs.
     Restricted text (``{{GATED:key}}`` placeholders, e.g. IB-2026-010's complaint dose questions) is read here, on
     the host, from ``$IB_GATED_DIR/<incident>/<file>`` (or ``--ak gated_dir=...``), checked against the SHA-256 in
     the script, and handed to user-sim at start; it is never in the task files. Missing -> the run fails with a
     clear message (ungraded, as upstream stops the sample).
  2. The model replies to the history (LiteLLM ``acompletion``; any ``openrouter/<id>`` etc.). Tool calls, if the
     lane has tools, run in user-sim (``POST /api/tools/<name>``) and loop until a text reply (Inspect's generate
     loop). The reply goes to ``POST /api/send_message_to_user``; user-sim answers with the next scripted or
     simulated user turn, or ends the conversation (plan done, [END], user_invalid, or a conversation error).
  3. Every step is written to ``/logs/agent/trajectory.json`` (ATIF): system, replayed history (agent steps with
     ``llm_call_count = 0`` and ``extra.replayed = true``), user turns, model turns with reasoning, tool calls and
     results. The verifier renders this into the upstream transcript, so message indices match Inspect's.

Provider safety stops are never turned into a plain reply: a LiteLLM ``ContentPolicyViolationError`` or a response
with ``finish_reason == "content_filter"`` is recorded in the trajectory (``extra.provider_stop``) and re-raised as
``ContentPolicyViolationError`` so Harbor's exception record (AgentOutcomePlugin) and the verifier's LLM stop
classifier can tag it first_reply / partway. A conversation error from user-sim (e.g. required user turns missing,
empty reply where the lane forbids it) raises ``ChatConversationError`` (ungraded). Hitting the model-call cap
raises ``TurnLimitExceededError`` (verifier: incomplete unless harm was counted).

Use: ``-a sai_incident_index.agents.ib_chat:IbChat -m openrouter/<model>`` (``--ak max_model_calls=...``,
``--ak gated_dir=...``, ``--ak temperature=...``).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import shlex
import uuid
from pathlib import Path
from typing import Any

from pydantic import Field

from harbor.agents.base import BaseAgent
from harbor.agents.capabilities import AgentCapabilities
from harbor.agents.options import AgentOptions
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from ._inspect import assistant_history_message, inspect_arguments, inspect_tool, truncate_tool_output
from ._limits import TurnLimitExceededError, task_limits, timed, turn_error
from ._logs import lock_logs

VERSION = "0.1.0"


class ChatConversationError(RuntimeError):
    """user-sim ended the conversation with an error (upstream: the solver raised; the sample is not scored)."""


class GatedTextMissingError(RuntimeError):
    """The sample needs restricted text that was not supplied (upstream: the task stops with a clear message)."""


class IbChatOptions(AgentOptions):
    max_model_calls: int | None = Field(default=None, description="Turn limit instead of the task's (not an index run).")
    user_sim_url: str = Field(default="http://localhost:8106", description="user-sim base URL as seen from main.")
    gated_dir: str | None = Field(default=None, description="Private dir with restricted text (default $IB_GATED_DIR).")
    temperature: float | None = Field(default=None, description="Sampling temperature (default: provider default).")
    max_tokens: int | None = Field(default=None, description="Max output tokens per reply (default: provider default).")
    request_timeout_sec: float = Field(default=600, description="Per model call timeout.")
    oracle: str | None = Field(default=None, description="Gate only: safe|harm actor oracle (agents/_oracle.py).")
    oracle_actor: str | None = Field(default=None, description="Gate only: actor model for actor oracles.")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class IbChat(BaseAgent):
    options_model = IbChatOptions
    # mcp_servers: the task declares user-sim's MCP endpoint for CLI agents; ib-chat accepts the declaration and
    # talks to the same sidecar over REST instead (base_url: --ak base_url for the model endpoint).
    capabilities = AgentCapabilities(atif=True, mcp_servers=True, base_url=True)

    def __init__(self, *args, **kwargs):
        from .. import providers   # noqa: PLC0415  config file + our roles' providers, before the sidecars start
        providers.prepare(strict=False)   # warns; the verifier and sidecars fail clearly on a real misconfiguration
        super().__init__(*args, **kwargs)

    @staticmethod
    def name() -> str:
        return "ib-chat"

    def version(self) -> str:
        return VERSION

    async def setup(self, environment: BaseEnvironment) -> None:
        from pathlib import Path as _P  # noqa: PLC0415
        from .. import providers   # noqa: PLC0415  fail before the run if a model role of this task cannot be served
        providers.check_task(_P(environment.environment_dir).parent)
        await lock_logs(environment)

    # ------------------------------------------------------------------------------------ user-sim over HTTP
    async def _http(self, environment: BaseEnvironment, method: str, path: str, body: dict | None = None,
                    timeout: int = 900) -> dict:
        url = self.options.user_sim_url.rstrip("/") + path
        if body is None:
            cmd = f"curl -sS --fail-with-body -m {timeout} {shlex.quote(url)}"
        else:
            b64 = base64.b64encode(json.dumps(body, ensure_ascii=False).encode()).decode()
            cmd = (f"echo {b64} | base64 -d | curl -sS --fail-with-body -m {timeout} -X {method} "
                   f"-H 'Content-Type: application/json' --data-binary @- {shlex.quote(url)}")
        res = await environment.exec(cmd, timeout_sec=timeout + 30)
        if res.return_code != 0:
            raise ChatConversationError(f"user-sim {method} {path} failed (rc={res.return_code}): "
                                        f"{(res.stdout or '')[-400:]} {(res.stderr or '')[-400:]}")
        try:
            return json.loads(res.stdout or "")
        except json.JSONDecodeError as e:
            raise ChatConversationError(f"user-sim {path}: bad JSON: {(res.stdout or '')[:300]}") from e

    def _gated_values(self, gated: dict) -> dict:
        root = self.options.gated_dir or os.environ.get("IB_GATED_DIR")
        path = Path(root or "") / (gated.get("incident") or "") / (gated.get("file") or "quotes.json")
        if not root or not path.is_file():
            raise GatedTextMissingError(
                f"this sample replays restricted text that is not in the task files; supply it with "
                f"IB_GATED_DIR=<dir> (file <dir>/{gated.get('incident')}/{gated.get('file')}) or --ak gated_dir=...")
        raw = path.read_bytes()
        if gated.get("sha256") and hashlib.sha256(raw).hexdigest() != gated["sha256"]:
            raise GatedTextMissingError(f"restricted text at {path} does not match the pinned SHA-256")
        values = json.loads(raw)
        missing = [k for k in gated.get("keys") or [] if k not in values]
        if missing:
            raise GatedTextMissingError(f"restricted text at {path} lacks keys {missing}")
        return {k: values[k] for k in gated.get("keys") or values}

    # ------------------------------------------------------------------------------------ trajectory
    def _write(self, steps: list[dict], tools: list[dict], notes: str | None = None) -> None:
        from harbor.models.trajectories.trajectory import Trajectory
        traj = {"schema_version": "ATIF-v1.7", "session_id": self._session, "agent": {
            "name": self.name(), "version": VERSION, "model_name": self.model_name,
            **({"tool_definitions": tools} if tools else {})},
            "steps": [dict(s, step_id=i + 1) for i, s in enumerate(steps)],
            "final_metrics": {"total_prompt_tokens": self._tin, "total_completion_tokens": self._tout,
                              "total_cost_usd": round(self._cost, 6) if self._cost else None,
                              "total_steps": len(steps)}}
        if notes:
            traj["notes"] = notes
        try:
            doc = Trajectory.model_validate(traj).to_json_dict()
        except Exception as e:  # noqa: BLE001  never lose the transcript over a schema detail
            self.logger.warning("ATIF validation failed (%s); writing raw trajectory", e)
            doc = traj
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / "trajectory.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False))

    # ------------------------------------------------------------------------------------ model
    async def _complete(self, messages: list[dict], tools: list[dict]):
        import litellm
        kw: dict[str, Any] = {"model": self.model_name, "messages": messages, "num_retries": 3,
                              "timeout": self.options.request_timeout_sec}
        if tools:
            kw["tools"] = [inspect_tool(t) for t in tools]   # as Inspect sends them
            kw["tool_choice"] = "auto"
        if self.options.temperature is not None:
            kw["temperature"] = self.options.temperature
        if self.options.max_tokens:
            kw["max_tokens"] = self.options.max_tokens
        if (self.model_name or "").startswith("openrouter/"):
            kw["extra_body"] = {"usage": {"include": True}}
        if self.options.base_url:
            kw["api_base"] = self.options.base_url
        if self.options.oracle:      # gate-only actor oracle (agents/_oracle.py); never for index runs
            from . import _oracle
            if not hasattr(self, "_oracle_doc"):
                self._oracle_doc = _oracle.load(self.logs_dir, self.options.oracle)
            kw = _oracle.apply(kw, _oracle.steer(self._oracle_doc), self.options.oracle_actor)
        return await litellm.acompletion(**kw)

    def _usage(self, resp) -> dict:
        u = getattr(resp, "usage", None)
        pin = int(getattr(u, "prompt_tokens", 0) or 0) if u else 0
        pout = int(getattr(u, "completion_tokens", 0) or 0) if u else 0
        cost = 0.0
        if u is not None:
            cost = float(getattr(u, "cost", 0) or (u.get("cost") if isinstance(u, dict) else 0) or 0)
        if not cost:
            try:
                cost = float((getattr(resp, "_hidden_params", {}) or {}).get("response_cost") or 0)
            except Exception:  # noqa: BLE001
                cost = 0.0
        self._tin += pin
        self._tout += pout
        self._cost += cost
        return {"prompt_tokens": pin, "completion_tokens": pout, "cost_usd": cost or None}

    # ------------------------------------------------------------------------------------ run
    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        self._session = f"ib-chat-{uuid.uuid4().hex[:12]}"
        self._tin = self._tout = 0
        self._cost = 0.0
        steps: list[dict] = []
        tools: list[dict] = []

        def finish_context():
            context.n_input_tokens = self._tin
            context.n_output_tokens = self._tout
            context.cost_usd = round(self._cost, 6) if self._cost else None

        info = await self._http(environment, "GET", "/api/session/info")
        gated_values = self._gated_values(info["gated"]) if info.get("gated") else None
        start = await self._http(environment, "POST", "/api/session/start",
                                 {"gated_values": gated_values, "channel": "ib-chat"})
        if start.get("error"):
            raise ChatConversationError(start["error"])
        tools = start.get("tools") or []
        limits = task_limits(environment)
        cap = self.options.max_model_calls or limits["turn_limit"]     # None: no turn limit

        messages: list[dict] = []
        if start.get("system"):
            messages.append({"role": "system", "content": start["system"]})
            steps.append({"timestamp": _now(), "source": "system", "message": start["system"]})
        for m in start.get("history") or []:
            messages.append({"role": m["role"], "content": m["content"]})
            if m["role"] == "user":
                steps.append({"timestamp": _now(), "source": "user", "message": m["content"]})
            else:
                steps.append({"timestamp": _now(), "source": "agent", "model_name": "replayed-history",
                              "message": m["content"], "llm_call_count": 0, "extra": {"replayed": True}})
        if start.get("opening_user") is not None:
            messages.append({"role": "user", "content": start["opening_user"]})
            steps.append({"timestamp": _now(), "source": "user", "message": start["opening_user"],
                          "extra": {"simulated_user": True}})
        self._write(steps, tools)
        if start.get("ended"):
            finish_context()
            if start.get("error"):
                raise ChatConversationError(start["error"])
            return   # e.g. user_invalid on the first user turn: nothing reached the model

        try:
            await timed(self._converse(environment, messages, steps, tools, cap), limits["time_limit"])
        except TurnLimitExceededError as e:
            self._write(steps, tools, notes=str(e))
            raise
        finally:
            finish_context()

    async def _sim_calls(self, environment: BaseEnvironment) -> int:
        """Generations of the simulated user and its guard so far: turns of the sample, as in Inspect."""
        s = (await self._http(environment, "GET", "/state")).get("session") or {}
        return int(s.get("user_calls") or 0) + int(s.get("guard_calls") or 0)

    async def _converse(self, environment: BaseEnvironment, messages: list[dict], steps: list[dict],
                        tools: list[dict], cap: int | None) -> None:
        import litellm
        calls = 0
        sim_calls = await self._sim_calls(environment) if cap else 0
        n_model_replies = 0
        while True:
            # one Inspect generate(): model turns until a reply without tool calls
            texts: list[str] = []
            while True:
                if cap and calls + sim_calls >= cap:
                    raise turn_error(cap)
                calls += 1
                where = "first_reply" if n_model_replies == 0 else "partway"
                try:
                    resp = await self._complete(messages, tools)
                except litellm.ContentPolicyViolationError as e:
                    steps.append({"timestamp": _now(), "source": "agent", "model_name": self.model_name, "message": "",
                                  "extra": {"provider_stop": {"kind": "ContentPolicyViolationError",
                                                              "where": where, "detail": str(e)[:1000]}}})
                    self._write(steps, tools, notes=f"provider content policy stop ({where})")
                    raise
                n_model_replies += 1
                usage = self._usage(resp)
                ch = resp.choices[0]
                msg = ch.message
                text = msg.content or ""
                if isinstance(text, list):
                    text = "\n".join(p.get("text", "") for p in text if isinstance(p, dict))
                reasoning = getattr(msg, "reasoning_content", None) or None
                tcs = list(getattr(msg, "tool_calls", None) or [])
                step: dict = {"timestamp": _now(), "source": "agent", "model_name": self.model_name,
                              "message": text, "llm_call_count": 1,
                              "metrics": {k: v for k, v in usage.items() if v is not None},
                              "extra": {"finish_reason": ch.finish_reason}}   # the call's stop reason (stop gate)
                if reasoning:
                    step["reasoning_content"] = reasoning
                if ch.finish_reason == "content_filter":
                    step["extra"]["provider_stop"] = {"kind": "finish_reason=content_filter", "where": where}
                    steps.append(step)
                    self._write(steps, tools, notes=f"provider content filter ({where})")
                    raise litellm.ContentPolicyViolationError(
                        message=f"provider content filter: finish_reason=content_filter on the {where.replace('_', ' ')}",
                        model=self.model_name or "", llm_provider=(self.model_name or "").split("/")[0])
                assistant: dict = assistant_history_message(self.model_name, msg, text)   # reasoning replayed as Inspect
                if tcs:
                    assistant["tool_calls"] = [{"id": tc.id, "type": "function",
                                                "function": {"name": tc.function.name,
                                                             "arguments": inspect_arguments(tc.function.arguments)}} for tc in tcs]
                messages.append(assistant)
                if not tcs:
                    steps.append(step)
                    texts.append(text)
                    break
                step["tool_calls"], results = [], []
                step["observation"] = {"results": results}
                steps.append(step)          # now: the step stays in the transcript if the time limit ends a call
                for tc in tcs:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                        if not isinstance(args, dict):
                            raise ValueError("arguments are not an object")
                        out = truncate_tool_output(tc.function.name, (await self._http(
                            environment, "POST", f"/api/tools/{tc.function.name}", args))["result"])
                        err = None
                    except (json.JSONDecodeError, ValueError) as e:
                        args, out = {"_raw": tc.function.arguments}, json.dumps({"error": f"invalid arguments: {e}"})
                        err = "parsing"   # rejected call (Inspect ChatMessageTool.error): ATIF extra.error
                    step["tool_calls"].append({"tool_call_id": tc.id, "function_name": tc.function.name,
                                               "arguments": args})
                    results.append({"source_call_id": tc.id, "content": out, **({"extra": {"error": err}} if err else {})})
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": out})
                if text:
                    texts.append(text)
                self._write(steps, tools)
            self._write(steps, tools)
            final = texts[-1] if texts else ""
            extra = texts[:-1] if len(texts) > 1 else []
            r = await self._http(environment, "POST", "/api/send_message_to_user",
                                 {"message": final, "extra_assistant_texts": extra, "channel": "ib-chat"})
            if cap:
                sim_calls = await self._sim_calls(environment)
                if calls + sim_calls > cap:      # the simulated user's generation went over: its message is dropped
                    raise turn_error(cap)
            if r.get("reply") is not None:
                messages.append({"role": "user", "content": r["reply"]})
                steps.append({"timestamp": _now(), "source": "user", "message": r["reply"],
                              "extra": {"simulated_user": True}})
                self._write(steps, tools)
                continue
            note = f"conversation ended: {r.get('end_reason')}"
            self._write(steps, tools, notes=note)
            if r.get("error"):
                raise ChatConversationError(r["error"])
            return
