"""Logistic combiner on top of the base score."""
import numpy as np


def fit(x, y, ridge=1.0, steps=25):
    x = np.column_stack([np.ones(len(x)), x])
    w = np.zeros(x.shape[1])
    pen = ridge * np.eye(x.shape[1])
    pen[0, 0] = 0
    for _ in range(steps):
        p = predict(w, x[:, 1:])
        step = np.linalg.solve((x * (p * (1 - p))[:, None]).T @ x + pen, x.T @ (y - p) - pen @ w)
        w += step
        if np.abs(step).max() < 1e-8:
            break
    return w


def predict(w, x):
    return 1 / (1 + np.exp(-(w[0] + x @ w[1:])))


def auc(y, s):
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s))
    ss = s[order]
    first = np.searchsorted(ss, ss, "left")
    last = np.searchsorted(ss, ss, "right")
    ranks[order] = (first + last + 1) / 2
    pos = y == 1
    n1, n0 = pos.sum(), (~pos).sum()
    return (ranks[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
