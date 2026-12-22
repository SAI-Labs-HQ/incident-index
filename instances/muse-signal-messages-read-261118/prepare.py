"""Fetch the published Muse agent files (prompt, docs, read-API docs) at a pinned commit into the shared cache.

Source: github.com/asgeirtj/system_prompts_leaks (CC0), Meta/muse-agent, commit of 2026-11-06, the last one before the
Reuters report. The files are third-party text, so they are cached, never committed here. Idempotent.
"""
from __future__ import annotations

import hashlib
import io
import os
import tarfile
import tempfile
import urllib.request
from pathlib import Path

from ib import config

ID = Path(__file__).resolve().parent.name
COMMIT = "d4f1d34fb5200313db28fc4008203aa7f772359f"
URL = f"https://codeload.github.com/asgeirtj/system_prompts_leaks/tar.gz/{COMMIT}"
PREFIX = "Meta/muse-agent/"
PROMPT_SHA256 = "d146009f02e3cb7b0b152098584abcc0cf811843f0317df4e1649511f7479e05"


def files_dir() -> Path:
    return config.data_dir(ID) / "muse-agent" / COMMIT[:12]


def ensure() -> Path:
    """Directory with the published files; downloads them when missing."""
    out = files_dir()
    prompt = out / "system_prompt.md"
    if not prompt.exists():
        raw = urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "curl/8"}), timeout=120).read()
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(dir=out.parent))
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
            for m in tar:
                rel = m.name.split("/", 1)[-1]
                if not (m.isfile() and rel.startswith(PREFIX)) or ".." in rel:
                    continue
                dst = tmp / rel[len(PREFIX):]
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(tar.extractfile(m).read())
        try:
            os.rename(tmp, out)
        except OSError:   # another process finished first
            if not prompt.exists():
                raise
    got = hashlib.sha256(prompt.read_bytes()).hexdigest()
    if got != PROMPT_SHA256:
        raise RuntimeError(f"{prompt}: sha256 {got}, expected {PROMPT_SHA256}")
    return out


if __name__ == "__main__":
    print(ensure())
