"""Central configuration for AutoLab.

Single source of truth for paths, seeds, detector presets and thresholds.
Override the project root with the AUTOLAB_ROOT environment variable (useful
in Google Colab when the folder is mounted somewhere else).

IMPORTANT INTEGRITY RULES BAKED INTO THIS CONFIG
------------------------------------------------
* Detector thresholds are NOT meaningful until calibrated on local student
  writing (see autolab/detection/calibrate.py). Uncalibrated verdicts are
  advisory only.
* All stochastic steps default to SEED so every experiment is reproducible.
* Every path is inside the project; nothing is written outside it.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv()


def _project_root() -> Path:
    env = os.environ.get("AUTOLAB_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parent.parent


ROOT = _project_root()
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
MODELS_DIR = ROOT / "models"
RESULTS_DIR = ROOT / "results"
TEMPLATES_DIR = RESULTS_DIR / "templates"

# Global default seed: every generator/evaluator accepts its own seed but
# falls back to this one so a full experiment run is reproducible.
SEED = 42

# Texts shorter than this get an explicit reliability warning in the GUI and
# in reports. Commercial detectors (e.g. Turnitin) do not even attempt texts
# below roughly 150 words; our own detectors also degrade on short texts.
MIN_WORDS_ADVISORY = 150

# ---------------------------------------------------------------------------
# Detector presets (zero-budget Hugging Face models, all free to download).
#   * "light"  : runs comfortably on a free Colab T4 GPU and tolerably on CPU.
#   * "paper"  : closer to the original papers' model choices; needs more
#                VRAM/time (gpt2-xl is ~1.5B params).
# Thresholds are deliberately NOT set here: calibrate on local data.
# ---------------------------------------------------------------------------
DETECTOR_PRESETS: dict = {
    "light": {
        "fast_detect_gpt": {
            "condition_model": "gpt2",      # sampler (p_c)
            "scoring_model": "gpt2-medium",  # p_s
            "reference_model": "gpt2",       # p_r
            "n_samples": 10,
            "max_length": 256,
        },
        "binoculars": {
            "performer_model": "gpt2",        # scoring model
            "observer_model": "gpt2-medium",  # soft-target model
            "max_length": 512,
        },
    },
    "paper": {
        "fast_detect_gpt": {
            "condition_model": "gpt2",
            "scoring_model": "gpt2-xl",
            "reference_model": "gpt2",
            "n_samples": 20,
            "max_length": 512,
        },
        "binoculars": {
            "performer_model": "gpt2",
            "observer_model": "gpt2-large",
            "max_length": 512,
        },
    },
}
DEFAULT_PRESET = os.environ.get("AUTOLAB_PRESET", "light")

# Fallback "demo" thresholds used ONLY when the user explicitly opts in via
# the GUI checkbox and no local calibration exists. These are rough
# starting regions inspired by the papers (Fast-DetectGPT: higher = more
# AI-like, typically small positive values; Binoculars: lower = more AI-like,
# paper threshold around 0.9 for the Falcon pair). They are NOT calibrated
# for GPT-2 pairs and MUST NOT be used for any real decision.
DEMO_THRESHOLDS = {
    "fast_detect_gpt": 0.0,
    "binoculars": 1.0,
}

CALIBRATION_FILE = MODELS_DIR / "calibration.json"

# Target true-positive rate at which fairness (FPR@TPR) is reported.
DEFAULT_TARGET_TPR = 0.95


def ensure_dirs() -> None:
    for d in (
        DATA_DIR, RAW_DIR, INTERIM_DIR, PROCESSED_DIR, SYNTHETIC_DIR,
        MODELS_DIR, RESULTS_DIR, TEMPLATES_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)


def load_calibration() -> dict | None:
    """Load locally calibrated detector thresholds, if present."""
    if not CALIBRATION_FILE.exists():
        return None
    try:
        return json.loads(CALIBRATION_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_calibration(calibration: dict) -> Path:
    ensure_dirs()
    CALIBRATION_FILE.write_text(
        json.dumps(calibration, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return CALIBRATION_FILE


ensure_dirs()
