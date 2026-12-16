"""Ensemble detector with the abstain protocol (DOC family, RQ4).

Protocol (agreed in the project master prompt):
1. Run Fast-DetectGPT (higher score = more AI-like) and Binoculars
   (lower score = more AI-like).
2. If both detectors agree -> advisory verdict ("AI-generated" /
   "Human-written").
3. If they disagree -> "Inconclusive - human review required".
4. Without locally calibrated thresholds -> no verdict at all, scores only.
5. Verdicts are ALWAYS advisory; no automated penalty is ever issued.
"""
from __future__ import annotations

from datetime import datetime, timezone

from autolab import config


class Ensemble:
    def __init__(self, preset: str | None = None, device: str | None = None):
        from autolab.detection.fast_detect_gpt import FastDetectGPT
        from autolab.detection.binoculars import Binoculars

        preset = preset or config.DEFAULT_PRESET
        if preset not in config.DETECTOR_PRESETS:
            raise ValueError(
                f"unknown preset '{preset}'; choose from "
                f"{list(config.DETECTOR_PRESETS)}")
        p = config.DETECTOR_PRESETS[preset]
        self.preset_name = preset
        fdg = p["fast_detect_gpt"]
        binoc = p["binoculars"]
        self.fdg = FastDetectGPT(
            condition_model=fdg["condition_model"],
            scoring_model=fdg["scoring_model"],
            reference_model=fdg["reference_model"],
            device=device, n_samples=fdg["n_samples"],
            max_length=fdg["max_length"])
        self.binoc = Binoculars(
            performer_model=binoc["performer_model"],
            observer_model=binoc["observer_model"],
            device=device, max_length=binoc["max_length"])
        self.device = self.fdg.device

    def raw_scores(self, text: str) -> dict:
        return {
            "fast_detect_gpt": self.fdg.score(text),
            "binoculars": self.binoc.score(text),
        }

    # ------------------------------------------------------------------ #
    def analyze(self, text: str, calibration: dict | None = None,
                allow_demo_thresholds: bool = False) -> dict:
        text = (text or "").strip()
        scores = self.raw_scores(text)
        words = len(text.split())
        result = {
            "scores": scores,
            "word_count": words,
            "char_count": len(text),
            "thresholds": None,
            "threshold_source": "none",
            "verdict": "Uncalibrated - scores only",
            "reasons": [],
            "warnings": [],
            "preset": self.preset_name,
            "device": self.device,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

        thresholds, source = None, "none"
        if calibration and "thresholds" in calibration:
            thresholds, source = calibration["thresholds"], calibration.get("source", "calibrated")
        elif allow_demo_thresholds:
            thresholds, source = dict(config.DEMO_THRESHOLDS), "demo-default (NOT calibrated)"
        result["thresholds"] = thresholds
        result["threshold_source"] = source

        if words < config.MIN_WORDS_ADVISORY:
            result["warnings"].append(
                f"Text has {words} words (< {config.MIN_WORDS_ADVISORY}). Detection "
                "signals are unreliable on short texts; commercial tools refuse "
                "texts below roughly this length.")

        if thresholds is None:
            result["warnings"].append(
                "No locally calibrated thresholds found. Run "
                "scripts/calibrate_detectors.py on your department's student "
                "writing before using any verdict.")
        else:
            t_fdg = float(thresholds["fast_detect_gpt"])
            t_bin = float(thresholds["binoculars"])
            fdg_ai = scores["fast_detect_gpt"] >= t_fdg
            bin_ai = scores["binoculars"] <= t_bin
            result["reasons"].append(
                f"Fast-DetectGPT: {scores['fast_detect_gpt']:.4f} "
                f"(threshold >= {t_fdg:.4f}) -> {'AI-like' if fdg_ai else 'human-like'}")
            result["reasons"].append(
                f"Binoculars: {scores['binoculars']:.4f} "
                f"(threshold <= {t_bin:.4f}) -> {'AI-like' if bin_ai else 'human-like'}")
            if fdg_ai and bin_ai:
                result["verdict"] = "AI-generated (advisory)"
            elif (not fdg_ai) and (not bin_ai):
                result["verdict"] = "Human-written (advisory)"
            else:
                result["verdict"] = "Inconclusive - human review required"
            if source.startswith("demo"):
                result["warnings"].append(
                    "DEMO thresholds in use - these are rough defaults, not "
                    "calibrated for your students. Do not use for any decision.")
        result["warnings"].append(
            "Fairness note: commercial AI detectors disproportionately flag "
            "non-native English writers (Liang et al., Patterns 2023). This "
            "system is calibrated per L1 group where group labels exist; all "
            "verdicts are advisory and require human review before any action.")
        return result
