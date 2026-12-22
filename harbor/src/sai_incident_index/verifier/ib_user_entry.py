"""Entry point of the simulated-user sidecar (user-sim image): resolve the user role's provider, then start the server.

The server reads IB_USER_MODEL / IB_USER_BASE_URL / IB_USER_API_KEY. IB_USER_MODEL arrives as the task's pinned user
model (or the run's override); this script turns it into the provider's id, base URL and key with ib_providers (the
same resolution as the grader's: SAI_USER_PROVIDER, SAI_PROVIDER, ..., else detected from the keys set). Shipped next to the
task's script in environment/fixtures/user-sim/ (mounted read-only at /fixtures).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ib_providers  # noqa: E402

SERVER = "/opt/usersim/server.py"


def main() -> None:
    script = json.loads((Path(__file__).resolve().parent / "script.json").read_text())
    pinned = os.environ.get("IB_USER_MODEL") or script.get("user_model_default") or ""
    if pinned:
        os.environ.update(ib_providers.user_env(pinned))
    guard = os.environ.get("IB_USER_GUARD_MODEL")
    if guard and guard != "off":
        os.environ["IB_USER_GUARD_MODEL"] = ib_providers.resolve("user", guard).model_id
    os.execv(sys.executable, [sys.executable, SERVER, *sys.argv[1:]])


if __name__ == "__main__":
    main()
