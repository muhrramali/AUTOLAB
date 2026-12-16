#!/usr/bin/env python3
"""Calibrate the AI-text detectors on YOUR labelled student writing (RQ4).

    python scripts/calibrate_detectors.py --csv data/raw/doc/calibration.csv \
        --text-col text --label-col label --group-col l1_group \
        --target-tpr 0.95 --preset light

CSV contract: one row per text; label 0 = human (written by your students),
1 = AI-generated. Human rows should carry the writer's L1 group code so the
per-group FPR report works. Requires torch + transformers.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autolab import config  # noqa: E402
from autolab.detection.calibrate import (  # noqa: E402
    calibration_report_text, calibrate, load_texts_from_csv)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", required=True)
    ap.add_argument("--text-col", default="text")
    ap.add_argument("--label-col", default="label")
    ap.add_argument("--group-col", default="l1_group")
    ap.add_argument("--target-tpr", type=float, default=config.DEFAULT_TARGET_TPR)
    ap.add_argument("--preset", default=config.DEFAULT_PRESET,
                    choices=list(config.DETECTOR_PRESETS))
    ap.add_argument("--dry-run", action="store_true",
                    help="score and report but do not save calibration.json")
    args = ap.parse_args()

    df = load_texts_from_csv(args.csv, args.text_col, args.label_col,
                             args.group_col)
    print(f"loaded {len(df)} texts "
          f"(human={int((df['label'] == 0).sum())}, "
          f"ai={int((df['label'] == 1).sum())}, "
          f"groups={sorted(df[args.group_col].astype(str).unique())[:8]})")

    cal = calibrate(df[args.text_col].tolist(), df["label"].tolist(),
                    groups=df[args.group_col].astype(str).tolist(),
                    target_tpr=args.target_tpr, preset=args.preset,
                    save=not args.dry_run)
    print(calibration_report_text(cal))
    if args.dry_run:
        print("dry-run: calibration NOT saved")
    else:
        print(f"saved: {config.CALIBRATION_FILE}")


if __name__ == "__main__":
    main()
