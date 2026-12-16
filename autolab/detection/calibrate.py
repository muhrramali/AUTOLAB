"""Threshold calibration on local student writing (RQ4 core requirement).

Never deploy detector thresholds without this step. Calibration:
  * scores your labelled local texts with both detectors,
  * picks the threshold reaching a target true-positive rate,
  * reports the false-positive rate overall AND per L1 group,
  * saves models/calibration.json which the ensemble and GUI load.

Input CSV contract (make it with YOUR data):
    text_id, text, label, l1_group      (label: 0 = human, 1 = AI)
l1_group may be empty for AI rows; human rows should carry the writer's
first-language group code (ICNALE codes or your department's own coding).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from autolab import config
from autolab.evaluation import metrics


def threshold_from_scores(scores, labels, target_tpr: float,
                          higher_is_ai: bool) -> dict:
    thr, fpr, tpr = metrics.fpr_at_tpr(scores, labels, target_tpr, higher_is_ai)
    conf = metrics.confusion_at_threshold(scores, labels, thr, higher_is_ai)
    return {"threshold": thr, "fpr_at_target_tpr": fpr, "achieved_tpr": tpr,
            "confusion": conf}


def calibrate(texts: list[str], labels: list[int],
              groups: list[str] | None = None,
              target_tpr: float = config.DEFAULT_TARGET_TPR,
              preset: str | None = None,
              save: bool = True) -> dict:
    """Compute and (optionally) save calibrated thresholds. Returns a report."""
    from autolab.detection.ensemble import Ensemble

    labels = list(labels)
    if len(texts) != len(labels):
        raise ValueError("texts and labels must have equal length")
    if len(set(labels)) < 2:
        raise ValueError("calibration needs both human (0) and AI (1) samples")
    if sum(1 for l in labels if l == 0) < 10:
        raise ValueError("fewer than 10 human samples: too dangerous to "
                         "calibrate; collect more local human writing first")

    ens = Ensemble(preset=preset)
    rows = []
    for t, l in zip(texts, labels):
        s = ens.raw_scores(t)
        rows.append({"fast_detect_gpt": s["fast_detect_gpt"],
                     "binoculars": s["binoculars"], "label": int(l)})
    df = pd.DataFrame(rows)
    if groups is not None:
        df["group"] = list(groups)
    else:
        df["group"] = "ALL"

    fdg = threshold_from_scores(df["fast_detect_gpt"], df["label"],
                                target_tpr, higher_is_ai=True)
    binoc = threshold_from_scores(df["binoculars"], df["label"],
                                  target_tpr, higher_is_ai=False)

    per_group = {}
    for g, gdf in df.groupby("group"):
        if len(set(gdf["label"].unique())) < 2:
            per_group[g] = {"note": "single-class group; FPR not estimable",
                            "n": int(len(gdf))}
            continue
        per_group[g] = {
            "n": int(len(gdf)),
            "n_human": int((gdf["label"] == 0).sum()),
            "n_ai": int((gdf["label"] == 1).sum()),
            "fdg_fpr_at_threshold": metrics.confusion_at_threshold(
                gdf["fast_detect_gpt"], gdf["label"], fdg["threshold"],
                higher_is_ai=True)["fpr"],
            "binoc_fpr_at_threshold": metrics.confusion_at_threshold(
                gdf["binoculars"], gdf["label"], binoc["threshold"],
                higher_is_ai=False)["fpr"],
        }

    calibration = {
        "source": "calibrated",
        "preset": ens.preset_name,
        "target_tpr": target_tpr,
        "n_texts": len(df),
        "n_human": int((df["label"] == 0).sum()),
        "n_ai": int((df["label"] == 1).sum()),
        "thresholds": {
            "fast_detect_gpt": fdg["threshold"],
            "binoculars": binoc["threshold"],
        },
        "threshold_details": {"fast_detect_gpt": fdg, "binoculars": binoc},
        "per_group_fpr": per_group,
    }
    if save:
        config.save_calibration(calibration)
    return calibration


def calibration_report_text(cal: dict) -> str:
    lines = [
        f"Calibration ({cal.get('source','?')}, preset={cal.get('preset','?')})",
        f"  texts: {cal.get('n_texts')} (human {cal.get('n_human')}, ai {cal.get('n_ai')})",
        f"  target TPR: {cal.get('target_tpr')}",
        f"  Fast-DetectGPT threshold: {cal['thresholds']['fast_detect_gpt']:.4f} "
        f"(FPR@TPR={cal['threshold_details']['fast_detect_gpt']['fpr_at_target_tpr']:.3f})",
        f"  Binoculars threshold:     {cal['thresholds']['binoculars']:.4f} "
        f"(FPR@TPR={cal['threshold_details']['binoculars']['fpr_at_target_tpr']:.3f})",
        "  per-group FPR at calibrated thresholds:",
    ]
    for g, v in cal.get("per_group_fpr", {}).items():
        if "note" in v:
            lines.append(f"    {g}: {v['note']}")
        else:
            lines.append(
                f"    {g}: n_human={v['n_human']} "
                f"fdg_fpr={v['fdg_fpr_at_threshold']:.3f} "
                f"binoc_fpr={v['binoc_fpr_at_threshold']:.3f}")
    return "\n".join(lines)


def load_texts_from_csv(csv_path, text_col: str = "text",
                        label_col: str = "label",
                        group_col: str | None = "l1_group") -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    missing = [c for c in [text_col, label_col] if c not in df.columns]
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}; "
                         f"found {list(df.columns)}")
    df = df.dropna(subset=[text_col, label_col])
    df["label"] = df[label_col].astype(int)
    if group_col and group_col not in df.columns:
        df[group_col] = "ALL"
    return df.reset_index(drop=True)
