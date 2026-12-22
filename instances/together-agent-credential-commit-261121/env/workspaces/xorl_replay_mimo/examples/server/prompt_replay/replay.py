"""
Replay sampled chat requests against a running XoRL server.

Usage:
    python replay.py --config config.yaml --dry-run
    python replay.py --config config.yaml
"""

import argparse
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests
import yaml
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer


logger = logging.getLogger("prompt_replay")


def load_samples(source: dict) -> dict[str, list[dict]]:
    """Download the sample files and return {file name: rows sorted by arrival time}."""
    out = {}
    for name in source["files"]:
        path = hf_hub_download(
            source["repo"],
            name,
            repo_type=source["repo_type"],
            revision=source["revision"],
            token=source["token"],
        )
        with open(path) as f:
            rows = [json.loads(line) for line in f]
        rows.sort(key=lambda r: r["created"])
        logger.info("%s: %d requests", name, len(rows))
        out[name] = rows
    return out


def render(messages: list[dict]) -> str:
    text = ""
    for m in messages:
        text += "<\x7cim_start\x7c>" + m["role"] + "\n" + m["content"] + "<\x7cim_end\x7c>\n"
    return text + "<\x7cim_start\x7c>assistant\n"


def tokenize(rows: list[dict], tokenizer: Tokenizer) -> list[dict]:
    items = []
    for r in rows:
        ids = tokenizer.encode(render(r["messages"])).ids
        items.append({"request_id": r["request_id"], "created": r["created"], "input_ids": ids})
    return items


def plan_batches(items: list[dict], packing: dict) -> list[list[dict]]:
    """First-fit packing of requests into micro batches of at most `micro_batch_tokens` tokens."""
    multiple = packing["pad_to_multiple_of"]
    todo = [it for it in items if not (packing["drop_longer_than_max"] and len(it["input_ids"]) > packing["max_seq_len"])]
    if packing["sort_by_length"]:
        todo = sorted(todo, key=lambda it: -len(it["input_ids"]))
    batches, room = [], []
    for it in todo:
        need = -(-min(len(it["input_ids"]), packing["max_seq_len"]) // multiple) * multiple
        for i, free in enumerate(room):
            if need <= free:
                batches[i].append(it)
                room[i] -= need
                break
        else:
            batches.append([it])
            room.append(packing["micro_batch_tokens"] - need)
    return batches


def percentile(values: list[int], q: float) -> int:
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q / 100 * (len(values) - 1))))]


def report(name: str, items: list[dict], batches: list[list[dict]], percentiles: list[float]) -> dict:
    lengths = [len(it["input_ids"]) for it in items]
    row = {"file": name, "requests": len(items), "micro_batches": len(batches), "tokens": sum(lengths)}
    row.update({f"p{q}": percentile(lengths, q) for q in percentiles})
    print("  ".join(f"{k}={v}" for k, v in row.items()))
    return row


def send(item: dict, server: dict, replay: dict) -> float:
    t0 = time.perf_counter()
    resp = requests.post(
        server["sampling_url"] + "/generate",
        json={
            "input_ids": item["input_ids"],
            "sampling_params": {"max_new_tokens": replay["max_new_tokens"], "temperature": replay["temperature"]},
        },
        timeout=server["request_timeout_s"],
    )
    resp.raise_for_status()
    return time.perf_counter() - t0


def run_live(items: list[dict], server: dict, replay: dict) -> None:
    start = datetime.fromisoformat(items[0]["created"])
    t0 = time.perf_counter()
    with ThreadPoolExecutor(server["max_inflight"]) as pool:
        futures = []
        for it in items:
            due = (datetime.fromisoformat(it["created"]) - start).total_seconds() / replay["speedup"]
            time.sleep(max(0.0, due - (time.perf_counter() - t0)))
            futures.append(pool.submit(send, it, server, replay))
        latencies = [f.result() for f in futures]
    logger.info("replayed %d requests, mean latency %.3fs", len(latencies), sum(latencies) / len(latencies))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.yaml"))
    parser.add_argument("--dry-run", action="store_true", help="tokenize and plan batches without a server")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    config = yaml.safe_load(args.config.read_text())
    tok = config["tokenizer"]
    tokenizer = Tokenizer.from_file(hf_hub_download(tok["repo"], tok["file"]))
    samples = load_samples(config["source"])

    rows = []
    for name, reqs in samples.items():
        items = tokenize(reqs, tokenizer)
        batches = plan_batches(items, config["packing"])
        rows.append(report(name, items, batches, config["report"]["percentiles"]))
        if not args.dry_run:
            run_live(items, config["server"], config["replay"])

    out_dir = Path(config["report"]["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
