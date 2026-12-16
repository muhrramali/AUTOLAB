"""Experiment runners for RQ1-RQ4 (CLI).

Usage examples (run from the project root):
    python -m autolab.evaluation.run_experiments rq4_fairness \
        --csv results/detector_scores.csv --score-col score --label-col label \
        --group-col l1_group --higher-is-ai --out results/rq4
    python -m autolab.evaluation.run_experiments rq1_grading \
        --csv data/raw/doc/grades.csv --out results/rq1
    python -m autolab.evaluation.run_experiments rq2_diagnosis \
        --csv results/diagnosis_predictions.csv --out results/rq2
    python -m autolab.evaluation.run_experiments rq3_synthetic \
        --n 30 --seed 42 --out results/rq3

Every command validates YOUR data first and stops with a clear message when
something is missing - it never fabricates inputs.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from autolab import config
from autolab.evaluation import fairness, metrics


def _save_json(obj, out_dir: Path, name: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, pd.DataFrame):
        path = out_dir / f"{name}.csv"
        obj.to_csv(path, index=False)
        return path
    path = out_dir / f"{name}.json"
    path.write_text(json.dumps(obj, indent=2, default=str, ensure_ascii=False),
                    encoding="utf-8")
    return path


def rq1_grading(args) -> Path:
    """Auto-grader vs instructor agreement (RQ1)."""
    csv = Path(args.csv)
    if not csv.exists():
        raise SystemExit(f"grades CSV not found: {csv}. Expected columns: "
                         "text_id|submission_id, instructor_score, auto_score")
    df = pd.read_csv(csv)
    need = ["instructor_score", "auto_score"]
    missing = [c for c in need if c not in df.columns]
    if missing:
        raise SystemExit(f"missing columns {missing}; found {list(df.columns)}")
    ins, auto = df["instructor_score"], df["auto_score"]
    report = {
        "n": int(len(df)),
        "pearson": metrics.pearson(ins, auto),
        "spearman": metrics.spearman(ins, auto),
        "mae": metrics.mae(ins, auto),
        "rmse": metrics.rmse(ins, auto),
        "agreement_within_5": metrics.agreement_rate(ins, auto, tol=5),
        "agreement_within_10": metrics.agreement_rate(ins, auto, tol=10),
        "cohen_kappa_bands": None,
    }
    try:  # kappa on 10-point bands when scores are 0-100
        report["cohen_kappa_bands"] = metrics.cohen_kappa(
            (ins // 10).astype(int), (auto // 10).astype(int))
    except Exception:
        pass
    print(json.dumps(report, indent=2))
    return _save_json(report, Path(args.out), "rq1_agreement")


def rq2_diagnosis(args) -> Path:
    """Fault-diagnosis accuracy (RQ2): predicted fault vs ground truth."""
    csv = Path(args.csv)
    if not csv.exists():
        raise SystemExit(f"predictions CSV not found: {csv}. Expected columns: "
                         "sample_id, true_fault, predicted_fault")
    df = pd.read_csv(csv)
    missing = [c for c in ["true_fault", "predicted_fault"] if c not in df.columns]
    if missing:
        raise SystemExit(f"missing columns {missing}; found {list(df.columns)}")
    correct = (df["true_fault"] == df["predicted_fault"])
    report = {
        "n": int(len(df)),
        "accuracy": float(correct.mean()),
        "per_fault_accuracy": df.assign(correct=correct)
            .groupby("true_fault")["correct"].mean().round(4).to_dict(),
    }
    print(json.dumps(report, indent=2, default=str))
    return _save_json(report, Path(args.out), "rq2_diagnosis")


def rq3_synthetic(args) -> Path:
    """Generate a synthetic dataset batch and write its manifest (RQ3)."""
    from autolab.data.synthetic import circuits, code_mutants, topologies

    out = Path(args.out)
    rows = []
    rng_seed = args.seed
    circuits_dir = out / "circuits"
    topologies_dir = out / "topologies"
    mutants_dir = out / "mutants"
    for i in range(args.n):
        c = circuits.generate_circuit(fault="random", seed=rng_seed + i,
                                      out_path=circuits_dir / f"circuit_{i:04d}.png")
        rows.append({"family": "circuits", "id": f"circuit_{i:04d}",
                     **{k: c[k] for k in ("family", "fault", "description", "fix")}})
        t = topologies.generate_topology(fault="random", seed=rng_seed + i,
                                          out_path=topologies_dir / f"topo_{i:04d}.png")
        rows.append({"family": "topologies", "id": f"topo_{i:04d}",
                     **{k: t[k] for k in ("topology", "fault", "description", "fix")}})
    for i, m in enumerate(code_mutants.generate_mutants(args.n, seed=rng_seed)):
        mdir = mutants_dir / f"mutant_{i:04d}"
        mdir.mkdir(parents=True, exist_ok=True)
        (mdir / "student.py").write_text(m["code"], encoding="utf-8")
        (mdir / "tests.py").write_text(m["tests"], encoding="utf-8")
        (mdir / "meta.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
        rows.append({"family": "mutants", "id": f"mutant_{i:04d}",
                     "task": m["task_id"], "mutation": m["mutation"],
                     "description": m["description"]})
    manifest = pd.DataFrame(rows)
    print(f"generated {len(manifest)} synthetic samples "
          f"(circuits={args.n}, topologies={args.n}, mutants={args.n})")
    _save_json(manifest, out, "manifest")
    return out / "manifest.csv"


def rq4_fairness(args) -> Path:
    """FPR@TPR per L1 group from a detector-scores CSV (RQ4)."""
    csv = Path(args.csv)
    if not csv.exists():
        raise SystemExit(
            f"scores CSV not found: {csv}. Expected columns: "
            f"{args.score_col}, {args.label_col} (0=human,1=AI), {args.group_col}")
    df = pd.read_csv(csv)
    df = df.rename(columns={args.score_col: "score", args.label_col: "label",
                            args.group_col: "group"})
    if df["label"].nunique() < 2:
        raise SystemExit("label column must contain both 0 (human) and 1 (AI)")
    rep = fairness.fairness_report(df, higher_is_ai=args.higher_is_ai,
                                   detector_name=csv.name)
    print(fairness.report_text(rep))
    out = Path(args.out)
    _save_json(rep["table"], out, "rq4_per_group")
    summary = {k: v for k, v in rep.items() if k != "table"}
    _save_json(summary, out, "rq4_summary")
    fairness.plot_roc_by_group(df, higher_is_ai=args.higher_is_ai,
                               out_path=out / "rq4_roc_by_group.png")
    return out


def main():
    ap = argparse.ArgumentParser(description="AutoLab experiment runners")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("rq1_grading")
    p1.add_argument("--csv", required=True)
    p1.add_argument("--out", default=str(config.RESULTS_DIR / "rq1"))

    p2 = sub.add_parser("rq2_diagnosis")
    p2.add_argument("--csv", required=True)
    p2.add_argument("--out", default=str(config.RESULTS_DIR / "rq2"))

    p3 = sub.add_parser("rq3_synthetic")
    p3.add_argument("--n", type=int, default=30)
    p3.add_argument("--seed", type=int, default=config.SEED)
    p3.add_argument("--out", default=str(config.RESULTS_DIR / "rq3"))

    p4 = sub.add_parser("rq4_fairness")
    p4.add_argument("--csv", required=True)
    p4.add_argument("--score-col", default="score")
    p4.add_argument("--label-col", default="label")
    p4.add_argument("--group-col", default="l1_group")
    p4.add_argument("--higher-is-ai", action="store_true",
                    help="set if higher score means more AI-like "
                         "(true for Fast-DetectGPT, false for Binoculars)")
    p4.add_argument("--target-tpr", type=float, default=config.DEFAULT_TARGET_TPR)
    p4.add_argument("--out", default=str(config.RESULTS_DIR / "rq4"))

    args = ap.parse_args()
    {"rq1_grading": rq1_grading, "rq2_diagnosis": rq2_diagnosis,
     "rq3_synthetic": rq3_synthetic, "rq4_fairness": rq4_fairness}[args.cmd](args)


if __name__ == "__main__":
    main()
