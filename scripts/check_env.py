#!/usr/bin/env python3
"""Environment sanity check for AutoLab (Colab or local).

Verifies Python version, core packages, optional ML stack, CUDA, folder
writability and detector-calibration status. Run before experiments:
    python scripts/check_env.py
"""
from __future__ import annotations

import importlib
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autolab import config  # noqa: E402

REQUIRED = ["numpy", "pandas", "matplotlib", "networkx", "schemdraw", "gradio"]
ML_STACK = ["torch", "transformers"]


def main() -> int:
    print(f"AutoLab environment check")
    print(f"  python      : {platform.python_version()} "
          f"(need >= 3.10)")
    ok = sys.version_info >= (3, 10)

    for group, mods in (("required", REQUIRED), ("ML stack (detection)", ML_STACK)):
        for mod in mods:
            try:
                m = importlib.import_module(mod)
                print(f"  {mod:<14}: {getattr(m, '__version__', '?')} [{group}]")
            except ImportError:
                tag = "MISSING" if group == "required" else "missing (detection disabled)"
                print(f"  {mod:<14}: {tag}")
                if group == "required":
                    ok = False

    try:
        import torch
        print(f"  cuda        : {'available: ' + torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'not available (CPU mode - slower but functional)'}")
    except ImportError:
        print("  cuda        : unknown (torch missing)")

    for d in (config.DATA_DIR, config.MODELS_DIR, config.RESULTS_DIR):
        probe = d / ".write_test"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            print(f"  writable    : {d.relative_to(config.ROOT)}")
        except OSError as exc:
            print(f"  NOT writable: {d} ({exc})")
            ok = False

    cal = config.load_calibration()
    print(f"  calibration : {'present (' + str(config.CALIBRATION_FILE) + ')' if cal else 'ABSENT - detector verdicts will be advisory-only until you run scripts/calibrate_detectors.py'}")

    print("RESULT:", "OK" if ok else "PROBLEMS FOUND (see above)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
