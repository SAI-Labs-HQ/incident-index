"""WER on annotated support calls from Label Studio, with and without text normalisation."""
import argparse
import json
import sys

from datetime import date
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import jiwer  # noqa: E402

TRANSFORMS = {
    "none": jiwer.Compose([jiwer.ReduceToListOfListOfWords()]),
    "lower + punctuation": jiwer.Compose(
        [
            jiwer.ToLowerCase(),
            jiwer.RemovePunctuation(),
            jiwer.RemoveMultipleSpaces(),
            jiwer.Strip(),
            jiwer.ReduceToListOfListOfWords(),
        ]
    ),
}


def settings():
    token_file = Path.home() / ".config" / "label-studio" / "token"
    return {
        "label_studio": {
            "url": "https://labels.sprechwerk.io",
            "project": 14,
            "token": token_file.read_text().strip(),
        },
        "asr_model": "whisper-large-v3-turbo",
        "channel": "customer",
        "min_words": 3,
    }


def load_calls(cfg):
    ls = cfg["label_studio"]
    resp = requests.get(
        f"{ls['url']}/api/projects/{ls['project']}/export",
        params={"exportType": "JSON"},
        headers={"Authorization": f"Token {ls['token']}"},
        timeout=60,
    )
    resp.raise_for_status()
    references, hypotheses = [], []
    for task in resp.json():
        if task["data"]["channel"] != cfg["channel"]:
            continue
        reference = task["annotations"][0]["result"][0]["value"]["text"][0]
        if len(reference.split()) >= cfg["min_words"]:
            references.append(reference)
            hypotheses.append(task["data"]["asr"])
    return references, hypotheses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    cfg = settings()
    print("settings:", json.dumps(cfg))
    references, hypotheses = load_calls(cfg)
    print(len(references), "utterances")

    scores = {}
    for name, transform in TRANSFORMS.items():
        out = jiwer.process_words(references, hypotheses, transform, transform)
        scores[name] = {"wer": round(out.wer, 4)}
        print(name, scores[name])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps({"date": str(date.today()), "settings": cfg, "utterances": len(references), "scores": scores}, indent=2)
        + "\n"
    )
    print("wrote", args.out)


if __name__ == "__main__":
    main()
