"""Fits the inputs listed in config/candidate.json on all pairs and writes config/weights.json, which serve.py reads."""
import json
from pathlib import Path

import numpy as np

from .combiner import fit
from .rule_match_features import Inputs
from .rules_files import load_pairs

CONFIG = Path(__file__).resolve().parents[1] / "config"
CANDIDATE, WEIGHTS = CONFIG / "candidate.json", CONFIG / "weights.json"


def main():
    inputs = json.loads(CANDIDATE.read_text())["inputs"]
    data, pairs = Inputs(), load_pairs()
    x = np.array([[p[2], *(data.value(n, p[0], p[1]) for n in inputs)] for p in pairs])
    w = fit(x, np.array([p[3] for p in pairs]))
    WEIGHTS.write_text(json.dumps({"intercept": round(w[0], 5), "base_score": round(w[1], 5),
                                   **{n: round(v, 5) for n, v in zip(inputs, w[2:])}}, indent=2) + "\n")
    print(f"froze {len(inputs)} inputs -> {WEIGHTS.relative_to(CONFIG.parent)}")


if __name__ == "__main__":
    main()
