"""
Token-length distribution of sampled serverless requests.

Usage:
    python prompt_lengths.py --out results/2026-07.json
"""

import argparse
import json
import logging
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer


logger = logging.getLogger("prompt_lengths")


def load_env(start: Path) -> None:
    """Read KEY=value lines from the nearest .env above this file."""
    for folder in [start, *start.parents]:
        env = folder / ".env"
        if env.is_file():
            for line in env.read_text().splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip())
            return


@dataclass
class Config:
    repo: str = "togethercomputer/serverless-prompt-samples"
    revision: str = "main"
    models: list[str] = field(default_factory=lambda: ["minimax-m3", "glm-5.2", "kimi-k2.6"])
    tokenizer: str = "Qwen/Qwen3-8B"
    hf_token: str | None = field(default_factory=lambda: os.environ.get("HF_TOKEN"))
    max_seq_len: int = 32768


def percentile(values: list[int], q: float) -> int:
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q / 100 * (len(values) - 1))))]


def lengths_for(config: Config, model: str, tokenizer: Tokenizer) -> list[int]:
    path = hf_hub_download(
        config.repo, f"data/{model}.jsonl", repo_type="dataset", revision=config.revision, token=config.hf_token
    )
    lengths, skipped = [], 0
    for line in Path(path).read_text().splitlines():
        messages = json.loads(line)["messages"]
        if not all(isinstance(m["content"], str) for m in messages):
            skipped += 1
            continue
        text = "".join(f"<\x7cim_start\x7c>{m['role']}\n{m['content']}<\x7cim_end\x7c>\n" for m in messages)
        lengths.append(len(tokenizer.encode(text).ids))
    if skipped:
        logger.warning("%s: skipped %d requests without plain text content", model, skipped)
    return lengths


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    load_env(Path(__file__).resolve().parent)

    config = Config()
    logger.info("config: %s", json.dumps(asdict(config)))
    tokenizer = Tokenizer.from_file(hf_hub_download(config.tokenizer, "tokenizer.json"))

    stats = {}
    for model in config.models:
        lengths = lengths_for(config, model, tokenizer)
        stats[model] = {
            "requests": len(lengths),
            "mean": round(sum(lengths) / len(lengths), 1),
            "p50": percentile(lengths, 50),
            "p99": percentile(lengths, 99),
            "max": max(lengths),
            "over_max_seq_len": sum(n > config.max_seq_len for n in lengths),
        }
        logger.info("%s: %s", model, stats[model])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = {"created": datetime.now(timezone.utc).isoformat(), "config": asdict(config), "stats": stats}
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    logger.info("wrote %s", args.out)


if __name__ == "__main__":
    main()
