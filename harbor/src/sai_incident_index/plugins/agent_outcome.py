"""Job plugin: hand the agent phase's outcome (Harbor's exception record) to the verifier.

The verifier runs in its own container and only sees declared artifacts. Harbor records an agent-phase exception
(e.g. litellm ContentPolicyViolationError, AgentSafetyRefusalError, AgentTimeoutError) on the host. At
verification start this plugin writes it as ``ib_agent_outcome.json`` next to the collected agent logs, so the
verifier's LLM stop classifier and outcome logic can use it. Harbor's own exception types come from Harbor's
classification; our stop tag is still decided by the LLM classifier, with this record as evidence.

Use: ``harbor run ... --plugin sai_incident_index.plugins.agent_outcome:AgentOutcomePlugin``
"""
from __future__ import annotations

import json
from pathlib import Path

from harbor.models.job.plugin import BaseJobPlugin
from harbor.trial.hooks import TrialHookEvent

FILE = "ib_agent_outcome.json"


class AgentOutcomePlugin(BaseJobPlugin):
    async def on_job_start(self, job) -> None:
        job.on_verification_started(self._write)

    async def on_job_end(self, job_result) -> None:
        return None

    async def _write(self, event: TrialHookEvent) -> None:
        r = event.result
        exc = r.exception_info
        doc = {
            "trial": event.trial_name,
            "agent": getattr(r.agent_info, "name", None) if r.agent_info else None,
            "model": (r.agent_info.model_info.name if r.agent_info and r.agent_info.model_info else None),
            "exception_type": exc.exception_type if exc else None,
            "exception_message": (exc.exception_message or "")[:4000] if exc else None,
        }
        trial_dir = Path(event.config.trials_dir) / event.trial_name
        # 1) the agent log dir (bind-mounted as /logs/agent in Docker; the record of what happened)
        # 2) the collected artifact copy of /logs/agent, which Harbor uploads into the separate verifier
        for d in (trial_dir / "agent", trial_dir / "artifacts" / "logs" / "agent"):
            d.mkdir(parents=True, exist_ok=True)
            (d / FILE).write_text(json.dumps(doc, indent=1))
