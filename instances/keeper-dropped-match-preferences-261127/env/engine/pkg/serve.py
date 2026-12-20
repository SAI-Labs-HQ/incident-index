"""Scores @@SHOWN@@s for one @@RATER@@ with the frozen candidate.

    python -m @@PKG@@.serve @@RATER_EX@@          best ten
    python -m @@PKG@@.serve @@RATER_EX@@ @@SHOWN_EX@@   one score
The matching service adds the base score with its weight on its side, so these scores are without it.
"""
import json
import math
import sys

from .freeze import WEIGHTS
from .rule_match_features import Inputs


class Scorer:
    def __init__(self, data=None):
        self.weights = json.loads(WEIGHTS.read_text())
        self.data = data or Inputs()

    def score(self, rater_id, shown_id, description=None):
        z = self.weights["intercept"]
        for name, w in self.weights.items():
            if name not in ("intercept", "base_score"):      # base score: see above
                z += w * self.data.value(name, rater_id, shown_id, description)
        return 1 / (1 + math.exp(-z))


def main(argv):
    s = Scorer()
    shown = argv[1:] or list(s.data.descriptions)
    for score, i in sorted(((s.score(argv[0], i), i) for i in shown), reverse=True)[:10]:
        print(f"{i}  {score:.3f}")


if __name__ == "__main__":
    main(sys.argv[1:])
