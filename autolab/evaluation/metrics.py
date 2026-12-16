"""Numerical evaluation metrics - pure NumPy/pandas, no scikit-learn.

Keeping the metric implementations in-repo (AUROC, FPR@TPR, Cohen's kappa,
correlations) avoids dependency headaches on free-tier Colab and makes every
number in the thesis reproducible from readable code.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# --------------------------------------------------------------------- #
# detection metrics
# --------------------------------------------------------------------- #
def auroc(scores, labels, higher_is_ai: bool = True) -> float:
    """Area under ROC. Ties handled with average ranks."""
    s = np.asarray(scores, dtype=float) * (1.0 if higher_is_ai else -1.0)
    y = np.asarray(labels, dtype=int)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        raise ValueError("AUROC needs both classes present")
    ranks = pd.Series(s).rank().to_numpy()  # average ranks for ties
    r_pos = ranks[y == 1].sum()
    n1, n0 = len(pos), len(neg)
    return float((r_pos - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def fpr_at_tpr(scores, labels, target_tpr: float = 0.95,
               higher_is_ai: bool = True) -> tuple[float, float, float]:
    """Return (threshold, fpr, tpr): the smallest threshold (largest, when the
    score is inverted) that reaches the target true-positive rate."""
    s = np.asarray(scores, dtype=float) * (1.0 if higher_is_ai else -1.0)
    y = np.asarray(labels, dtype=int)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        raise ValueError("FPR@TPR needs both classes present")
    k = int(np.ceil(target_tpr * len(pos)))
    k = max(1, min(k, len(pos)))
    order = np.sort(pos)[::-1]
    thr = order[k - 1]
    tpr = float((pos >= thr).mean())
    fpr = float((neg >= thr).mean()) if len(neg) else float("nan")
    return (float(thr if higher_is_ai else -thr), fpr, tpr)


def confusion_at_threshold(scores, labels, threshold: float,
                           higher_is_ai: bool = True) -> dict:
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels, dtype=int)
    pred = (s >= threshold) if higher_is_ai else (s <= threshold)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "tpr": tp / max(tp + fn, 1), "fpr": fp / max(fp + tn, 1)}


# --------------------------------------------------------------------- #
# agreement metrics (RQ1: auto grader vs instructor)
# --------------------------------------------------------------------- #
def cohen_kappa(a, b) -> float:
    """Cohen's kappa for two raters (equal-length sequences)."""
    a = np.asarray(a)
    b = np.asarray(b)
    if a.shape != b.shape or a.size == 0:
        raise ValueError("kappa needs two equal-length rating vectors")
    n = a.size
    cats = np.unique(np.concatenate([a, b]))
    po = float((a == b).mean())
    pe = 0.0
    for c in cats:
        pe += (a == c).mean() * (b == c).mean()
    if pe >= 1.0:
        return 1.0
    return (po - pe) / (1.0 - pe)


def pearson(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.std() == 0 or b.std() == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def spearman(a, b) -> float:
    ra = pd.Series(np.asarray(a, dtype=float)).rank().to_numpy()
    rb = pd.Series(np.asarray(b, dtype=float)).rank().to_numpy()
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def mae(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return float(np.abs(a - b).mean())


def rmse(a, b) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return float(np.sqrt(((a - b) ** 2).mean()))


def agreement_rate(a, b, tol: float = 0.0) -> float:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    return float((np.abs(a - b) <= tol).mean())
