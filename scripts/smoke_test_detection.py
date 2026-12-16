"""Real-model smoke test for the AutoLab detection stack (run manually).

Downloads the light-preset models once (gpt2 + gpt2-medium, ~2 GB total)
and scores two short texts end-to-end. NOT part of the automated test
suite; runs on Colab or any machine with internet.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from autolab.detection.ensemble import Ensemble  # noqa: E402

TEXT_HUMAN = (
    "so basically last night i tried building that led circuit again and "
    "honestly the multimeter was giving weird readings, my lab partner said "
    "maybe the battery is almost dead? we changed it and boom, 4.9 volts. "
    "not sure why the resistor got hot earlier, probably wrong value, i "
    "grabbed the wrong band color from the drawer again lol. anyway noted "
    "for the report: always check the battery first before blaming the "
    "resistor, lesson learned the hard way in this lab session."
)

TEXT_AI = (
    "In this experiment, the voltage divider circuit was constructed to "
    "analyze the relationship between input voltage and output voltage "
    "across a series resistance network. The theoretical output voltage "
    "was calculated using the standard voltage divider formula, and the "
    "measured values were recorded systematically. The results demonstrate "
    "excellent agreement with theoretical predictions, confirming the "
    "fundamental principles of voltage division in series circuits."
)


def main() -> None:
    print("loading light preset (first run downloads ~2 GB)...")
    ens = Ensemble(preset="light")
    print(f"loaded on {ens.device}: {ens.fdg.names} | {ens.binoc.names}")
    for label, text in (("human-ish", TEXT_HUMAN), ("ai-ish", TEXT_AI)):
        s = ens.raw_scores(text)
        print(f"[{label}] fast-detect-gpt={s['fast_detect_gpt']:+.4f}  "
              f"binoculars={s['binoculars']:.4f}")
    print("smoke test finished OK")


if __name__ == "__main__":
    main()
