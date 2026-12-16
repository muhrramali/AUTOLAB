"""Circuit fault diagnosis (CIRC family, RQ2).

Two modes:
1. Guided checklist (always available, zero compute): the standard questions
   an instructor asks when tracing a fault, generated per circuit family.
   Usable by a human reviewer, or programmatically by a vision model.
2. Optional local VLM (zero-budget): a small open vision-language model
   (default moondream2, ~3.7 GB) answers the same checklist questions about
   an uploaded schematic image. The model is OPTIONAL - everything works
   without it, and the questions/answers are logged so the RQ2 evaluation can
   score zero-shot diagnosis accuracy against synthetic ground truth.
"""
from __future__ import annotations

from pathlib import Path

from autolab.data.synthetic.circuits import FAMILY_FAULTS

CHECKLISTS = {
    "led": [
        "Is the power source value correct and the polarity as designed?",
        "Is the switch present and wired in series (not bypassed by a wire)?",
        "Is any resistor drawn as an open gap (broken path)?",
        "Is any resistor replaced by a plain wire (short circuit)?",
        "Is the LED symbol pointing in the correct direction (anode toward the resistor)?",
        "Is the ground connection present at the return node?",
    ],
    "divider": [
        "Are both resistors present with their specified values?",
        "Do the resistor values match the design specification?",
        "Is the output tap taken from the junction of R1 and R2?",
        "Is the ground connection present at the bottom rail?",
    ],
    "rc_filter": [
        "Is the resistor present (not an open gap, not a short)?",
        "Is the capacitor present and not shorted?",
        "If the capacitor is polarized, is the polarity correct?",
        "Is the ground connection present?",
    ],
    "rectifier": [
        "Does the diode point in the conducting direction (toward the capacitor)?",
        "Is the smoothing capacitor present and not shorted/open?",
        "Is the load resistor connected across the output?",
        "Is the ground connection present?",
    ],
}

FAULT_TO_QUESTIONS = {
    "open_resistor": "resistor drawn as an open gap",
    "shorted_resistor": "resistor replaced by a plain wire",
    "wrong_resistor_value": "resistor value differing from the specification",
    "reversed_diode": "diode pointing the wrong way",
    "reversed_led": "LED pointing the wrong way",
    "shorted_capacitor": "capacitor replaced by a wire",
    "open_capacitor": "capacitor drawn as an open gap",
    "wrong_capacitor_polarity": "electrolytic capacitor with reversed polarity",
    "missing_switch": "switch missing or bypassed by a wire",
    "open_ground": "missing ground connection",
}


def guided_checklist(family: str) -> list[str]:
    return list(CHECKLISTS.get(family, [
        "Is every component present (no gaps in the circuit path)?",
        "Are polarized components (diodes, LEDs, electrolytic capacitors) oriented correctly?",
        "Do component values match the specification?",
        "Is the ground/return connection present?",
    ]))


class LocalVLM:
    """Optional zero-budget vision-language model for schematic QA.

    Default checkpoint: vikhyatk/moondream2 (Apache-2.0). Requires
    transformers + torch + pillow. Set enabled=False (or never instantiate)
    to run checklist-only mode.
    """

    def __init__(self, model_id: str = "vikhyatk/moondream2",
                 device: str | None = None):
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as exc:
            raise RuntimeError(
                "LocalVLM needs torch and transformers "
                f"(pip install torch transformers). Missing: {exc}") from exc
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModelForCausalLM.from_pretrained(
            model_id, trust_remote_code=True,
            torch_dtype=torch.float16 if self.device.startswith("cuda")
            else torch.float32).to(self.device).eval()

    def ask(self, image_path: str | Path, question: str) -> str:
        from PIL import Image
        enc = self.model.encode_image(Image.open(image_path))
        return self.model.answer_question(enc, question, self.tok).strip()


def diagnose_image(image_path: str | Path, family: str | None = None,
                   vlm: LocalVLM | None = None) -> dict:
    """Run the CIRC diagnosis: checklist + optional VLM answers + suspicion."""
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(image_path)
    questions = guided_checklist(family)
    out = {
        "image": str(image_path),
        "family": family,
        "checklist": questions,
        "vlm_answers": None,
        "suspected_faults": [],
        "mode": "checklist-only" if vlm is None else "checklist+VLM",
    }
    if vlm is not None:
        answers = [vlm.ask(image_path, q) for q in questions]
        out["vlm_answers"] = answers
        negatives = ("no", "not", "isn't", "isn’t", "wrong", "reversed",
                     "missing", "absent", "open", "short")
        for q, a in zip(questions, answers):
            if any(n in a.lower() for n in negatives):
                out["suspected_faults"].append(
                    {"question": q, "answer": a})
    out["suspected_faults"] = out["suspected_faults"] or [
        {"note": "No anomaly indicated - compare with the checklist manually."}]
    return out


def evaluate_against_ground_truth(diagnosis: dict, true_fault: str) -> dict:
    """Map free-text suspicions to the fault catalogue and score (RQ2)."""
    from autolab.data.synthetic.circuits import FAULT_INFO
    text = " ".join(
        s.get("answer", "") + " " + s.get("question", "")
        for s in diagnosis.get("suspected_faults", []) if isinstance(s, dict))
    text = text.lower()
    keyword_map = {
        "open_resistor": ["resistor", "open"],
        "shorted_resistor": ["resistor", "short"],
        "wrong_resistor_value": ["resistor", "spec"],
        "reversed_diode": ["diode", "revers"],
        "reversed_led": ["led", "revers"],
        "shorted_capacitor": ["capacitor", "short"],
        "open_capacitor": ["capacitor", "open"],
        "wrong_capacitor_polarity": ["capacitor", "polarity"],
        "missing_switch": ["switch", "missing"],
        "open_ground": ["ground", "missing"],
    }
    predicted = None
    best_score = 0
    for fault, kws in keyword_map.items():
        score = sum(1 for k in kws if k in text)
        if score == len(kws) and score > best_score:
            predicted, best_score = fault, score
    return {
        "true_fault": true_fault,
        "predicted_fault": predicted,
        "correct": predicted == true_fault,
        "true_description": FAULT_INFO[true_fault][0] if true_fault in FAULT_INFO else "",
    }
