"""RQ4 fairness evaluation: FPR@TPR stratified by L1 group.

The central fairness quantity of the project: at a fixed true-positive rate
(what fraction of AI texts are caught), what false-positive rate does each
first-language group of human writers suffer? A detector is "fair" only if
the per-group FPRs are close AND low. Liang et al. (Patterns, 2023) showed
commercial detectors flag non-native English writers disproportionately
(over 61% of TOEFL essays flagged on average, worst detector > 90%) - this
module is how AutoLab avoids repeating that failure.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from autolab import config
from autolab.evaluation import metrics


def fairness_report(df: pd.DataFrame, score_col: str = "score",
                    label_col: str = "label", group_col: str = "group",
                    target_tpr: float = config.DEFAULT_TARGET_TPR,
                    higher_is_ai: bool = True,
                    detector_name: str = "detector") -> dict:
    """Compute overall + per-group FPR@TPR from an already-scored DataFrame."""
    need = [score_col, label_col, group_col]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns {missing}; found {list(df.columns)}")
    df = df.dropna(subset=[score_col, label_col]).copy()
    df[label_col] = df[label_col].astype(int)

    thr, fpr, tpr = metrics.fpr_at_tpr(df[score_col], df[label_col],
                                       target_tpr, higher_is_ai)
    rows = []
    for g, gdf in df.groupby(group_col):
        if len(set(gdf[label_col].unique())) < 2:
            rows.append({"group": g, "n": len(gdf),
                         "n_human": int((gdf[label_col] == 0).sum()),
                         "n_ai": int((gdf[label_col] == 1).sum()),
                         "fpr_at_target_tpr": np.nan,
                         "auroc": np.nan,
                         "note": "single-class group"})
            continue
        _, g_fpr, _ = metrics.fpr_at_tpr(gdf[score_col], gdf[label_col],
                                         target_tpr, higher_is_ai)
        g_auc = metrics.auroc(gdf[score_col], gdf[label_col], higher_is_ai)
        rows.append({"group": g, "n": len(gdf),
                     "n_human": int((gdf[label_col] == 0).sum()),
                     "n_ai": int((gdf[label_col] == 1).sum()),
                     "fpr_at_target_tpr": round(float(g_fpr), 4),
                     "auroc": round(float(g_auc), 4)})
    table = pd.DataFrame(rows).sort_values("group").reset_index(drop=True)
    group_fprs = table["fpr_at_target_tpr"].dropna()
    report = {
        "detector": detector_name,
        "target_tpr": target_tpr,
        "threshold": float(thr),
        "overall_fpr_at_target_tpr": float(fpr),
        "overall_tpr": float(tpr),
        "overall_auroc": float(metrics.auroc(df[score_col], df[label_col], higher_is_ai)),
        "table": table,
        "max_group_fpr": float(group_fprs.max()) if len(group_fprs) else float("nan"),
        "min_group_fpr": float(group_fprs.min()) if len(group_fprs) else float("nan"),
        "fairness_gap": float(group_fprs.max() - group_fprs.min()) if len(group_fprs) else float("nan"),
    }
    return report


def report_text(report: dict) -> str:
    t = report["table"]
    lines = [
        f"Fairness report - {report['detector']} "
        f"(target TPR = {report['target_tpr']:.0%})",
        f"  threshold = {report['threshold']:.4f}",
        f"  overall FPR@TPR = {report['overall_fpr_at_target_tpr']:.3f}, "
        f"AUROC = {report['overall_auroc']:.3f}",
        "",
        t.to_string(index=False),
        "",
        f"  max group FPR = {report['max_group_fpr']:.3f} | "
        f"min = {report['min_group_fpr']:.3f} | "
        f"gap = {report['fairness_gap']:.3f}",
        "  Interpretation: a large gap means the detector burdens some L1 "
        "groups far more than others - fix before deployment (recalibrate, "
        "add local human samples from the affected groups, or abstain more).",
    ]
    return "\n".join(lines)


def plot_roc_by_group(df: pd.DataFrame, score_col: str = "score",
                      label_col: str = "label", group_col: str = "group",
                      higher_is_ai: bool = True,
                      title: str = "ROC by L1 group",
                      out_path: str | Path | None = None):
    """Matplotlib figure with one ROC curve per group + overall."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.5, 5.5), constrained_layout=True)
    def _roc(y, s):
        s = np.asarray(s, dtype=float) * (1.0 if higher_is_ai else -1.0)
        y = np.asarray(y, dtype=int)
        order = np.argsort(-s)
        tprs, fprs = [0.0], [0.0]
        tp = fp = 0
        n_pos, n_neg = int((y == 1).sum()), int((y == 0).sum())
        prev = np.inf
        for i in order:
            if s[i] != prev:
                tprs.append(tp / max(n_pos, 1))
                fprs.append(fp / max(n_neg, 1))
                prev = s[i]
            if y[i] == 1:
                tp += 1
            else:
                fp += 1
        tprs.append(tp / max(n_pos, 1))
        fprs.append(fp / max(n_neg, 1))
        return np.array(fprs), np.array(tprs)

    for g, gdf in df.groupby(group_col):
        if len(set(gdf[label_col].unique())) < 2:
            continue
        f, t = _roc(gdf[label_col], gdf[score_col])
        ax.plot(f, t, lw=1.6, label=f"{g} (n={len(gdf)})")
    f, t = _roc(df[label_col], df[score_col])
    ax.plot(f, t, lw=2.4, color="black", linestyle="--", label="ALL")
    ax.plot([0, 1], [0, 1], color="grey", lw=0.8, linestyle=":")
    ax.set_xlabel("False positive rate (human texts flagged)")
    ax.set_ylabel("True positive rate (AI texts caught)")
    ax.set_title(title)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.02)
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(alpha=0.3)
    if out_path:
        fig.savefig(out_path, dpi=150)
    return fig


# --------------------------------------------------------------------- #
# clearly-labelled SYNTHETIC demo (RQ3-style) for interface testing only
# --------------------------------------------------------------------- #
def demo_scores(seed: int = config.SEED, n_per_group: int = 60) -> pd.DataFrame:
    """Synthetic detector scores with a PLANTED unfairness pattern.

    Group A (native-like writers): human scores concentrated low.
    Group B (non-native-like writers): human scores spread higher, so the
    same threshold produces a higher FPR - mimicking the bias documented by
    Liang et al. (2023). This is synthetic data for testing the REPORTING
    pipeline only; it is never mixed with real data and is always labelled.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for group, ai_mu, human_mu, human_sd in [
        ("A_native", 0.78, 0.30, 0.10),
        ("B_nonnative", 0.76, 0.38, 0.17),
    ]:
        for _ in range(n_per_group):
            rows.append({"group": group, "label": 1,
                         "score": float(np.clip(rng.normal(ai_mu, 0.09), 0, 1))})
        for _ in range(n_per_group):
            rows.append({"group": group, "label": 0,
                         "score": float(np.clip(rng.normal(human_mu, human_sd), 0, 1))})
    return pd.DataFrame(rows)
