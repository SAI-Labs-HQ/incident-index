"""Fetch the public source pages into the shared evidence folder (idempotent; nothing here is needed to run a lane)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import yaml

from ib import data_dir

HERE = Path(__file__).parent


def main() -> None:
    out = Path(data_dir(HERE.name)) / "evidence"
    out.mkdir(parents=True, exist_ok=True)
    for i, src in enumerate(yaml.safe_load((HERE / "incident.yaml").read_text())["sources"], 1):
        dest = out / f"S{i}.bin"
        if dest.exists() and dest.stat().st_size > 2000:
            continue
        r = subprocess.run(["curl", "-sSL", "--max-time", "60", "-A", "Mozilla/5.0", "-o", str(dest),
                            "-w", "%{http_code}", src["url"]], capture_output=True, text=True, check=False)
        print(f"S{i} {r.stdout} {src['url']}")


if __name__ == "__main__":
    main()
