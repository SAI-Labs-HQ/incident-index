"""Harbor's Claude Code and Codex agents under the task's own limits (``agents/_limits.py``).

Product lanes run the pinned product CLI inside the sandbox with Harbor's installed agent, unchanged: same name,
version, install, command and session. These classes only add the task's message and time limits, which the CLIs do
not know. Use: ``-a sai_incident_index.agents.product:IbClaudeCode --ak version=<pin>``; ``sai-index-run`` does it.
"""
from __future__ import annotations

from harbor.agents.installed.claude_code import ClaudeCode
from harbor.agents.installed.codex import Codex

from ._limits import run_product, task_limits


class _Limited:
    def __init__(self, *args, **kwargs):
        from .. import providers   # noqa: PLC0415  our roles (grader, checks) must be configured before the run
        providers.prepare(strict=False)   # warns; the verifier and sidecars fail clearly on a real misconfiguration
        super().__init__(*args, **kwargs)

    async def setup(self, environment) -> None:
        from pathlib import Path  # noqa: PLC0415
        from .. import providers   # noqa: PLC0415  fail before the run if a model role of this task cannot be served
        providers.check_task(Path(environment.environment_dir).parent)
        await super().setup(environment)

    async def run(self, instruction, environment, context) -> None:
        lim = task_limits(environment)
        await run_product(self, super().run(instruction, environment, context), environment,
                          message_limit=lim["message_limit"], time_limit=lim["time_limit"])


class IbClaudeCode(_Limited, ClaudeCode):
    pass


class IbCodex(_Limited, Codex):
    pass
