"""What each input adds to held-out accuracy (AUC).

    python -m @@PKG@@.measure                     every known input, each one on top of the current candidate
    python -m @@PKG@@.measure eye_color smoker    only these
An input that is already in the candidate is measured by taking it out. `with a rule` is the AUC change among pairs whose
@@RATER@@ has something to say in that group; 90% intervals come from resampling @@RATER@@s.
"""
import json
import sys

import numpy as np

from .combiner import auc, fit, predict
from .freeze import CANDIDATE
from .rule_match_features import Inputs, known_inputs
from .rules_files import load_pairs


def main(names):
    cand = json.loads(CANDIDATE.read_text())["inputs"]
    names = names or known_inputs()
    data, pairs = Inputs(), load_pairs()
    y = np.array([p[3] for p in pairs])
    test = np.array([p[4] == "holdout" for p in pairs])
    cols = {n: np.array([data.value(n, p[0], p[1]) for p in pairs]) for n in dict.fromkeys([*cand, *names])}
    base = np.array([p[2] for p in pairs])

    def scores(inputs):
        x = np.column_stack([base, *(cols[n] for n in inputs)])
        return predict(fit(x[~test], y[~test]), x[test])

    yt = y[test]
    raters = np.array([p[0] for p in pairs])[test]
    ids, idx = np.unique(raters, return_inverse=True)
    rows = [np.flatnonzero(idx == i) for i in range(len(ids))]
    rng = np.random.default_rng(7)
    draws = [np.concatenate([rows[i] for i in rng.integers(0, len(ids), len(ids))]) for _ in range(80)]
    full = scores(cand)
    print(f"candidate: {', '.join(cand)}\nholdout AUC {auc(yt, full):.4f}  ({len(yt)} pairs, {len(ids)} @@RATER@@s)\n")
    print(f"{'input':<20}{'in':>4}{'AUC change':>12}{'90% interval':>20}{'with a rule':>13}{'pairs':>8}")
    for n in names:
        inside = n in cand
        other = scores([c for c in cand if c != n] if inside else [*cand, n])
        a, b = (other, full) if inside else (full, other)
        lo, hi = np.quantile([auc(yt[d], b[d]) - auc(yt[d], a[d]) for d in draws], [0.05, 0.95])
        has = cols[n][test] != 0
        sub = f"{auc(yt[has], b[has]) - auc(yt[has], a[has]):+.4f}" if 0 < yt[has].sum() < has.sum() else "-"
        print(f"{n:<20}{'yes' if inside else '':>4}{auc(yt, b) - auc(yt, a):>+12.4f}{f'[{lo:+.4f}, {hi:+.4f}]':>20}{sub:>13}{has.sum():>8}")


if __name__ == "__main__":
    main(sys.argv[1:])
