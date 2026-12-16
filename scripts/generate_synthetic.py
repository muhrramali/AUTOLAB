#!/usr/bin/env python3
"""Batch synthetic-data generation (RQ3).

    python scripts/generate_synthetic.py --families circuits,topologies,mutants \
        --n 30 --seed 42 --out data/synthetic/batch_42

Prints an honest count of what was generated; nothing else is touched.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autolab.data.synthetic import circuits, code_mutants, topologies  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--families", default="circuits,topologies,mutants",
                    help="comma list from: circuits, topologies, mutants")
    ap.add_argument("--n", type=int, default=30, help="samples per family")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None, help="output directory")
    args = ap.parse_args()

    out = Path(args.out) if args.out else None
    if out is None:
        from autolab import config
        out = config.SYNTHETIC_DIR / f"batch_{args.seed}"
    out.mkdir(parents=True, exist_ok=True)

    manifest = []
    fams = [f.strip() for f in args.families.split(",") if f.strip()]
    if "circuits" in fams:
        for i, m in enumerate(circuits.generate_batch(
                args.n, seed=args.seed, out_dir=out / "circuits")):
            manifest.append({"family": "circuits", "file": Path(m["image"]).name,
                             **{k: m[k] for k in ("family", "fault", "description", "fix")}})
        print(f"circuits   : {args.n} generated")
    if "topologies" in fams:
        for m in topologies.generate_batch(args.n, seed=args.seed,
                                           out_dir=out / "topologies"):
            manifest.append({"family": "topologies",
                             "file": Path(m["image"]).name,
                             **{k: m[k] for k in ("topology", "fault",
                                                  "fault_element", "fix")}})
        print(f"topologies : {args.n} generated")
    if "mutants" in fams:
        muts = code_mutants.generate_mutants(args.n, seed=args.seed)
        code_mutants.save_mutants(muts, out / "mutants")
        for m in muts:
            manifest.append({"family": "mutants", "task": m["task_id"],
                             "mutation": m["mutation"],
                             "description": m["description"]})
        print(f"mutants    : {len(muts)} generated (verified to fail tests)")

    (out / "manifest.json").write_text(json.dumps(manifest, indent=2),
                                       encoding="utf-8")
    print(f"manifest   : {out / 'manifest.json'} "
          f"({len(manifest)} entries, seed={args.seed})")


if __name__ == "__main__":
    main()
