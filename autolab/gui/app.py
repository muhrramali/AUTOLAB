"""AutoLab GUI - a complete Gradio application for the whole project.

Tabs (one per artifact family + research-question tooling):
  Home              - project overview, environment check
  AI Text Detection - Fast-DetectGPT + Binoculars ensemble with abstain (DOC, RQ4)
  Fairness (RQ4)    - FPR@TPR stratified by L1 group + ROC curves
  Code Grader       - unit-test based grading with feedback (CODE, RQ1)
  Data Grader       - result-CSV contract grading (DATA, RQ1)
  Report Feedback   - structural rubric analysis (DOC, RQ1)
  Circuit Lab       - synthetic faulty circuits + guided/VLM diagnosis (CIRC, RQ2/RQ3)
  Network Lab       - synthetic faulted topologies + graph diagnosis (NET, RQ2/RQ3)
  Embedded Lab      - Arduino sketch + serial-log analysis (EMB, RQ1/RQ2)
  Synthetic Studio  - batch dataset generation with manifest (RQ3)

Run locally or in Google Colab:
    python -m autolab.gui.app          # or from the provided notebook
The app reads/writes only inside the project folder (results/ and data/).
"""
from __future__ import annotations

import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import gradio as gr

from autolab import config

DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo_tasks"

# --------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------- #
def _upload_path(f) -> Path | None:
    if f is None:
        return None
    if isinstance(f, (str, Path)):
        p = Path(f)
        return p if p.exists() else None
    if isinstance(f, list):
        return _upload_path(f[0]) if f else None
    name = getattr(f, "name", None)
    return Path(name) if name else None


def _read_text(f, fallback: str = "") -> str:
    p = _upload_path(f)
    if p is None:
        return fallback
    return p.read_text(encoding="utf-8", errors="replace")


def _save_json(data, prefix: str) -> Path:
    config.ensure_dirs()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    path = config.RESULTS_DIR / f"{prefix}_{stamp}.json"
    path.write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False),
                    encoding="utf-8")
    return path


def _zip_dir(src_dir: Path, zip_name: str) -> Path:
    src_dir = Path(src_dir)
    zip_path = config.RESULTS_DIR / zip_name
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(src_dir.parent))
    return zip_path


# --------------------------------------------------------------------- #
# Home: environment check
# --------------------------------------------------------------------- #
def _env_check():
    import importlib
    import platform
    import sys

    rows = [["python", platform.python_version()]]
    for mod in ("torch", "transformers", "gradio", "pandas", "numpy",
                "networkx", "matplotlib", "schemdraw"):
        try:
            m = importlib.import_module(mod)
            rows.append([mod, getattr(m, "__version__", "?")])
        except Exception:
            rows.append([mod, "NOT INSTALLED"])
    try:
        import torch
        rows.append(["cuda", "available" if torch.cuda.is_available() else "not available (CPU mode)"])
    except Exception:
        rows.append(["cuda", "unknown (torch not installed)"])
    cal = config.load_calibration()
    cal_msg = ("calibrated (models/calibration.json)" if cal
               else "NOT calibrated - run scripts/calibrate_detectors.py on your "
                    "department data before trusting any detector verdict")
    md = f"""**Project root**: `{config.ROOT}`
**Detector calibration**: {cal_msg}

Quick start:
1. Put your own datasets under `data/raw/` (see docs/DATA_CONTRACTS.md).
2. Calibrate detectors on your student writing: `python scripts/calibrate_detectors.py --csv ...`
3. Use the tabs above. Everything you run lands in `results/`."""
    return rows, md


# --------------------------------------------------------------------- #
# AI-text detection (DOC, RQ4)
# --------------------------------------------------------------------- #
_ENSEMBLES: dict = {}


def _get_ensemble(preset: str):
    if preset in _ENSEMBLES:
        return _ENSEMBLES[preset], f"Models already loaded (preset '{preset}')."
    try:
        from autolab.detection.ensemble import Ensemble
        ens = Ensemble(preset=preset)
    except ImportError as exc:
        return None, (f"ML stack unavailable ({exc}). Install with: "
                      "pip install torch transformers")
    except Exception as exc:  # noqa: BLE001
        return None, f"Model loading failed: {exc}"
    _ENSEMBLES[preset] = ens
    return ens, f"Loaded preset '{preset}' on {ens.device}."


def _run_detection(text: str, upload, preset: str, demo_thresholds: bool):
    text = _read_text(upload, fallback=text or "")
    if not text.strip():
        return "Paste text or upload a .txt file first.", None
    ens, msg = _get_ensemble(preset)
    if ens is None:
        return msg, None
    cal = config.load_calibration()
    try:
        result = ens.analyze(text, calibration=cal,
                             allow_demo_thresholds=demo_thresholds)
    except ValueError as exc:
        return f"Cannot score this text: {exc}", None
    except Exception as exc:  # noqa: BLE001
        return f"Detection failed: {exc}", None

    s = result["scores"]
    lines = [f"## Verdict: {result['verdict']}", "",
             f"- Fast-DetectGPT score: **{s['fast_detect_gpt']:.4f}** (higher = more AI-like)",
             f"- Binoculars score: **{s['binoculars']:.4f}** (lower = more AI-like)",
             f"- Threshold source: {result['threshold_source']}",
             f"- Words: {result['word_count']}", ""]
    if result["reasons"]:
        lines += ["**Reasoning**"] + [f"- {r}" for r in result["reasons"]]
    if result["warnings"]:
        lines += ["", "**Warnings**"] + [f"- {w}" for w in result["warnings"]]
    return "\n".join(lines), _save_json(result, "detection")


# --------------------------------------------------------------------- #
# Fairness (RQ4)
# --------------------------------------------------------------------- #
def _fairness_common(df, score_col, label_col, group_col, target_tpr, higher_is_ai, detector_name):
    from autolab.evaluation import fairness

    df = df.rename(columns={score_col: "score", label_col: "label",
                            group_col: "group"})
    rep = fairness.fairness_report(df, target_tpr=float(target_tpr),
                                   higher_is_ai=higher_is_ai,
                                   detector_name=detector_name)
    fig = fairness.plot_roc_by_group(df, higher_is_ai=higher_is_ai)
    summary = {k: v for k, v in rep.items() if k != "table"}
    files = [_save_json(summary, "fairness_summary")]
    table = rep["table"]
    return (fairness.report_text(rep), table, fig, files[0])


def _fairness_from_csv(upload, score_col, label_col, group_col, target_tpr,
                       higher_is_ai):
    import pandas as pd

    p = _upload_path(upload)
    if p is None:
        return "Upload a scores CSV first.", None, None, None
    try:
        df = pd.read_csv(p)
    except Exception as exc:  # noqa: BLE001
        return f"Could not read CSV: {exc}", None, None, None
    try:
        return _fairness_common(df, score_col, label_col, group_col,
                                target_tpr, higher_is_ai, p.name)
    except Exception as exc:  # noqa: BLE001
        return f"Fairness report failed: {exc}", None, None, None


def _fairness_demo():
    from autolab.evaluation import fairness

    df = fairness.demo_scores(seed=config.SEED)
    return _fairness_common(df, "score", "label", "group",
                            config.DEFAULT_TARGET_TPR, True,
                            "SYNTHETIC demo (not real students)")


# --------------------------------------------------------------------- #
# Code grader (CODE, RQ1)
# --------------------------------------------------------------------- #
def _grade_code(student_upload, tests_upload, demo_choice, timeout):
    from autolab.grading.code_grader import feedback_markdown, grade_code

    student_code = _read_text(student_upload)
    tests_code = _read_text(tests_upload)
    if demo_choice and demo_choice.startswith("voltage_divider"):
        task_dir = DEMO_DIR / "voltage_divider"
        if not student_code.strip():
            # use a known-buggy sample so the demo shows real grading
            student_code = ("def voltage_divider(vin, r1, r2):\n"
                            "    return vin * r1 / (r1 + r2)\n")
        if not tests_code.strip():
            tests_code = (task_dir / "tests.py").read_text(encoding="utf-8")
    if not student_code.strip():
        return "Upload student code (or pick the demo task) first.", None
    if not tests_code.strip():
        return "Upload a test module (or pick the demo task) first.", None
    try:
        report = grade_code(student_code, tests_code, timeout=int(timeout))
    except Exception as exc:  # noqa: BLE001
        return f"Grading failed: {exc}", None
    return feedback_markdown(report), _save_json(report, "code_grading")


# --------------------------------------------------------------------- #
# Data grader (DATA, RQ1)
# --------------------------------------------------------------------- #
def _grade_data(csv_upload, expected_upload):
    from autolab.grading.data_grader import feedback_markdown, grade_result_csv

    csv_p = _upload_path(csv_upload)
    exp_p = _upload_path(expected_upload)
    if exp_p is None:
        exp_p = DEMO_DIR / "expected_template.json"
    if csv_p is None:
        csv_p = DEMO_DIR / "demo_result.csv"
    try:
        report = grade_result_csv(csv_p, exp_p)
    except Exception as exc:  # noqa: BLE001
        return f"Grading failed: {exc}", None
    return feedback_markdown(report), _save_json(report, "data_grading")


# --------------------------------------------------------------------- #
# Report feedback (DOC, RQ1)
# --------------------------------------------------------------------- #
def _analyze_report(upload, text):
    from autolab.grading.report_feedback import feedback_markdown, analyze_report

    text = _read_text(upload, fallback=text or "")
    if not text.strip():
        return "Paste a report or upload a .txt/.md file first."
    report = analyze_report(text)
    return feedback_markdown(report)


# --------------------------------------------------------------------- #
# Circuit Lab (CIRC, RQ2/RQ3)
# --------------------------------------------------------------------- #
def _gen_circuit(family, fault, seed):
    from autolab.data.synthetic.circuits import generate_circuit

    meta = generate_circuit(family or "random", fault or "random",
                            seed=int(seed))
    return meta["image"], meta, "Circuit generated. Study the image, guess the fault, then press Reveal."


def _reveal_circuit(meta):
    if not meta:
        return "Generate a circuit first."
    return {k: v for k, v in meta.items() if k != "image"}


def _diagnose_circuit(image, family, use_vlm):
    from autolab.diagnosis.circuit_diagnosis import diagnose_image

    p = _upload_path(image)
    if p is None:
        return "Upload a circuit image (or generate one above) first.", None
    vlm = None
    if use_vlm:
        try:
            from autolab.diagnosis.circuit_diagnosis import LocalVLM
            vlm = LocalVLM()
        except Exception as exc:  # noqa: BLE001
            return (f"VLM unavailable ({exc}). Running checklist-only mode.",
                    None)
    fam = family if family in ("led", "divider", "rc_filter", "rectifier") else None
    diag = diagnose_image(p, family=fam, vlm=vlm)
    lines = [f"Mode: {diag['mode']}", "", "**Guided checklist**"]
    lines += [f"{i+1}. {q}" for i, q in enumerate(diag["checklist"])]
    if diag["vlm_answers"]:
        lines += ["", "**VLM answers**"]
        lines += [f"- {q}: {a}" for q, a in zip(diag["checklist"], diag["vlm_answers"])]
    if use_vlm:
        lines += ["", "**Suspected faults**"]
        lines += [f"- {s}" for s in diag["suspected_faults"]]
    return "\n".join(lines), _save_json(diag, "circuit_diagnosis")


def _build_circuit_dataset(n, families, seed):
    from autolab.data.synthetic.circuits import FAMILIES, generate_batch

    n = max(1, int(n))
    out = config.SYNTHETIC_DIR / f"circuits_bundle_{seed}"
    metas = []
    fams = [f for f in families if f in FAMILIES] or FAMILIES
    import random as _random

    rng = _random.Random(int(seed))
    for i in range(n):
        fam = fams[i % len(fams)]
        from autolab.data.synthetic.circuits import generate_circuit
        metas.append(generate_circuit(fam, "random", seed=int(seed) + i,
                                      out_path=out / f"circuit_{i:04d}.png"))
    (out / "manifest.json").write_text(json.dumps(metas, indent=2), encoding="utf-8")
    zpath = _zip_dir(out, f"circuits_n{n}_seed{seed}.zip")
    return f"Generated {n} circuits in {out}", zpath


# --------------------------------------------------------------------- #
# Network Lab (NET, RQ2/RQ3)
# --------------------------------------------------------------------- #
def _gen_topology(topology, fault, seed):
    from autolab.data.synthetic.topologies import generate_topology

    meta = generate_topology(topology or "random", fault or "random",
                             seed=int(seed))
    return meta["image"], meta, "Topology generated. Diagnose it, then press Reveal."


def _reveal_topology(meta):
    if not meta:
        return "Generate a topology first."
    return {k: v for k, v in meta.items() if k not in ("image", "graphml")}


def _diagnose_topology(upload, gateway_node):
    from autolab.diagnosis.network_diagnosis import (diagnose_graph,
                                                     findings_markdown,
                                                     highlight_image, load_topology)

    p = _upload_path(upload)
    if p is None:
        return "Upload a .graphml or edge-list .csv topology first.", None, None
    try:
        G = load_topology(p)
        gw = int(gateway_node) if str(gateway_node).strip() else 0
        diag = diagnose_graph(G, gateway=gw)
        img = highlight_image(G, diag,
                              config.RESULTS_DIR / f"network_diag_{datetime.now(timezone.utc).strftime('%H%M%S')}.png")
    except Exception as exc:  # noqa: BLE001
        return f"Diagnosis failed: {exc}", None, None
    return findings_markdown(diag), img, _save_json(diag, "network_diagnosis")


def _build_topology_dataset(n, seed):
    from autolab.data.synthetic.topologies import generate_batch

    n = max(1, int(n))
    out = config.SYNTHETIC_DIR / f"topologies_bundle_{seed}"
    metas = generate_batch(n, seed=int(seed), out_dir=out)
    (out / "manifest.json").write_text(json.dumps(metas, indent=2), encoding="utf-8")
    zpath = _zip_dir(out, f"topologies_n{n}_seed{seed}.zip")
    return f"Generated {n} topologies in {out}", zpath


# --------------------------------------------------------------------- #
# Embedded Lab (EMB, RQ1/RQ2)
# --------------------------------------------------------------------- #
def _analyze_sketch(upload, text):
    from autolab.diagnosis.embedded_diagnosis import analyze_ino, findings_markdown

    code = _read_text(upload, fallback=text or "")
    if not code.strip():
        code = (DEMO_DIR / "arduino" / "sample_sketch.ino").read_text(encoding="utf-8")
    findings = analyze_ino(code)
    note = ("Showing the BUNDLED DEMO sketch (it contains typical faults). "
            "Upload your own .ino to analyse real work.") if upload is None else ""
    md = findings_markdown(findings)
    if note:
        md = f"*{note}*\n\n" + md
    return md


def _analyze_log(upload, range_lo, range_hi):
    from autolab.diagnosis.embedded_diagnosis import analyze_serial_log, findings_markdown

    text = _read_text(upload)
    if not text.strip():
        text = (DEMO_DIR / "arduino" / "serial_log.csv").read_text(encoding="utf-8")
        note = "*Showing the BUNDLED DEMO log (stuck sensor, NaN, spike, gap).*"
    else:
        note = ""
    rng = None
    try:
        if str(range_lo).strip() and str(range_hi).strip():
            rng = (float(range_lo), float(range_hi))
    except ValueError:
        rng = None
    rep = analyze_serial_log(text, value_range=rng)
    md = (f"**{rep['n_samples']} samples analysed**\n\n"
          + findings_markdown(rep))
    return (f"{note}\n\n{md}").strip() if note else md


# --------------------------------------------------------------------- #
# Synthetic Studio (RQ3)
# --------------------------------------------------------------------- #
def _generate_studio(families, n, seed):
    n = max(1, int(n))
    out = config.SYNTHETIC_DIR / f"studio_bundle_{seed}"
    counts = []
    if "circuits" in families:
        from autolab.data.synthetic.circuits import generate_batch
        generate_batch(n, seed=int(seed), out_dir=out / "circuits")
        counts.append(f"circuits: {n}")
    if "topologies" in families:
        from autolab.data.synthetic.topologies import generate_batch
        generate_batch(n, seed=int(seed), out_dir=out / "topologies")
        counts.append(f"topologies: {n}")
    if "mutants" in families:
        from autolab.data.synthetic.code_mutants import generate_mutants, save_mutants
        muts = generate_mutants(n, seed=int(seed))
        save_mutants(muts, out / "mutants")
        counts.append(f"code mutants: {len(muts)} (verified test-failing)")
    zpath = _zip_dir(out, f"synthetic_studio_n{n}_seed{seed}.zip")
    return ("Generated " + ", ".join(counts) +
            f"\nAll files also saved under {out} (manifest JSONs included). "
            "RQ3 rule: synthetic data is always reported separately from your "
            "own department data."), zpath


# --------------------------------------------------------------------- #
# build the app
# --------------------------------------------------------------------- #
_HEADER = """
# AutoLab - AI-assisted lab assessment and academic integrity (zero-budget stack)
**Six artifact families** (CODE, EMB, DATA, DOC, CIRC, NET) | **RQ1** grading agreement
| **RQ2** fault diagnosis | **RQ3** synthetic data | **RQ4** fair AI-text detection.
Every output is advisory and reproducible (fixed seeds); nothing is fabricated.
"""

_FAIRNESS_NOTE = ("""
Commercial AI detectors disproportionately flag non-native English writers
(Liang et al., Patterns 2023: >61% of TOEFL essays flagged on average, worst
detector >90%). AutoLab therefore: calibrates thresholds on YOUR students,
reports FPR@TPR per L1 group, abstains when detectors disagree, and never
issues automated penalties.""")


def build_app() -> gr.Blocks:
    with gr.Blocks(theme=gr.themes.Soft(primary_hue="indigo"),
                   title="AutoLab") as demo:
        gr.Markdown(_HEADER)

        # ---------------- Home ---------------- #
        with gr.Tab("Home"):
            gr.Markdown((_FAIRNESS_NOTE + "\n\n**Environment check** - verify the "
                         "stack before running experiments."))
            env_btn = gr.Button("Run environment check", variant="primary")
            env_table = gr.Dataframe(headers=["component", "status"],
                                     label="Environment")
            env_md = gr.Markdown()
            env_btn.click(_env_check, inputs=None,
                          outputs=[env_table, env_md])
            gr.Markdown(("**Your data is primary.** Place departmental datasets "
                         "under `data/raw/` following `docs/DATA_CONTRACTS.md`; "
                         "create folder templates with "
                         "`python -m autolab.data.load_local --create doc`. "
                         "Public/synthetic data is a supplement and is always "
                         "reported separately."))

        # ---------------- AI Text Detection ---------------- #
        with gr.Tab("AI Text Detection (RQ4)"):
            gr.Markdown(_FAIRNESS_NOTE)
            with gr.Row():
                with gr.Column():
                    det_text = gr.Textbox(
                        label="Text to analyse (paste here or upload below)",
                        lines=10, placeholder="Paste the lab-report section...")
                    det_file = gr.File(label="or upload .txt / .md",
                                       file_types=[".txt", ".md"])
                    det_preset = gr.Dropdown(
                        choices=["light", "paper"], value=config.DEFAULT_PRESET,
                        label="Model preset (light = free-tier friendly)")
                    det_demo = gr.Checkbox(
                        label="Use DEMO thresholds when no calibration exists "
                              "(never use for real decisions)", value=False)
                    det_btn = gr.Button("Run ensemble detection", variant="primary")
                with gr.Column():
                    det_out = gr.Markdown(label="Result")
                    det_json = gr.File(label="Result JSON (saved to results/)")
            det_btn.click(_run_detection,
                          inputs=[det_text, det_file, det_preset, det_demo],
                          outputs=[det_out, det_json])

        # ---------------- Fairness (RQ4) ---------------- #
        with gr.Tab("Fairness (RQ4)"):
            gr.Markdown(("Upload a detector-scores CSV with columns for score, "
                         "label (0=human, 1=AI) and L1 group, or run the "
                         "clearly-labelled synthetic demo to test the pipeline."))
            with gr.Row():
                fair_file = gr.File(label="scores CSV", file_types=[".csv"])
                fair_score_col = gr.Textbox(value="score", label="score column")
                fair_label_col = gr.Textbox(value="label", label="label column")
                fair_group_col = gr.Textbox(value="l1_group", label="group column")
            with gr.Row():
                fair_tpr = gr.Slider(0.5, 1.0, value=config.DEFAULT_TARGET_TPR,
                                     step=0.01, label="target TPR")
                fair_higher = gr.Checkbox(value=True,
                                          label="higher score = more AI-like "
                                                "(Fast-DetectGPT; uncheck for Binoculars)")
            fair_btn = gr.Button("Compute FPR@TPR per group", variant="primary")
            fair_demo_btn = gr.Button("Run SYNTHETIC demo (seed 42)")
            fair_out = gr.Markdown()
            fair_table = gr.Dataframe(label="Per-group table")
            fair_plot = gr.Plot(label="ROC by group")
            fair_json = gr.File(label="Report JSON")
            fair_btn.click(_fairness_from_csv,
                           inputs=[fair_file, fair_score_col, fair_label_col,
                                   fair_group_col, fair_tpr, fair_higher],
                           outputs=[fair_out, fair_table, fair_plot, fair_json])
            fair_demo_btn.click(_fairness_demo, inputs=None,
                                outputs=[fair_out, fair_table, fair_plot, fair_json])

        # ---------------- Code Grader ---------------- #
        with gr.Tab("Code Grader (RQ1)"):
            gr.Markdown(("Upload the student's Python file and a unittest module "
                         "(must `from student import ...`). Or pick the demo task "
                         "to see grading on a deliberately buggy submission."))
            with gr.Row():
                code_student = gr.File(label="student .py", file_types=[".py"])
                code_tests = gr.File(label="tests .py", file_types=[".py"])
                code_demo = gr.Dropdown(
                    choices=["(none)", "voltage_divider (demo task)"],
                    value="(none)", label="demo task")
                code_timeout = gr.Slider(2, 60, value=10, step=1,
                                         label="test timeout (seconds)")
            code_btn = gr.Button("Grade submission", variant="primary")
            code_out = gr.Markdown()
            code_json = gr.File(label="Report JSON")
            code_btn.click(_grade_code,
                           inputs=[code_student, code_tests, code_demo,
                                   code_timeout],
                           outputs=[code_out, code_json])

        # ---------------- Data Grader ---------------- #
        with gr.Tab("Data Grader (RQ1)"):
            gr.Markdown(("Upload the student's result CSV and the expected.json "
                         "contract (template in autolab/data/demo_tasks/). "
                         "Leave both empty to run the bundled demo."))
            with gr.Row():
                data_csv = gr.File(label="student result CSV", file_types=[".csv"])
                data_expected = gr.File(label="expected.json",
                                        file_types=[".json"])
            data_btn = gr.Button("Grade data submission", variant="primary")
            data_out = gr.Markdown()
            data_json = gr.File(label="Report JSON")
            data_btn.click(_grade_data, inputs=[data_csv, data_expected],
                           outputs=[data_out, data_json])

        # ---------------- Report Feedback ---------------- #
        with gr.Tab("Report Feedback (RQ1)"):
            gr.Markdown(("Structural rubric analysis (sections, quantitative "
                         "evidence, figure references). Heuristic baseline - "
                         "transparent and interpretable, not a language model."))
            with gr.Row():
                rep_text = gr.Textbox(label="report text", lines=12,
                                      placeholder="Paste the lab report...")
                rep_file = gr.File(label="or upload .txt / .md",
                                   file_types=[".txt", ".md"])
            rep_btn = gr.Button("Analyse report", variant="primary")
            rep_out = gr.Markdown()
            rep_btn.click(_analyze_report, inputs=[rep_file, rep_text],
                          outputs=[rep_out])

        # ---------------- Circuit Lab ---------------- #
        with gr.Tab("Circuit Lab (CIRC, RQ2/RQ3)"):
            with gr.Row():
                with gr.Column():
                    gr.Markdown("**Generate synthetic faulty circuits**")
                    circ_family = gr.Dropdown(
                        choices=["random", "led", "divider", "rc_filter",
                                 "rectifier"], value="random", label="family")
                    circ_fault = gr.Textbox(
                        value="random", label="fault (or 'random')",
                        placeholder="e.g. reversed_diode")
                    circ_seed = gr.Number(value=config.SEED, precision=0,
                                          label="seed")
                    circ_gen_btn = gr.Button("Generate circuit", variant="primary")
                    circ_status = gr.Markdown()
                with gr.Column():
                    circ_img = gr.Image(label="schematic", type="filepath")
                    circ_reveal_btn = gr.Button("Reveal ground-truth fault")
                    circ_truth = gr.JSON(label="ground truth (hidden until reveal)")
            circ_state = gr.State()
            circ_gen_btn.click(_gen_circuit,
                               inputs=[circ_family, circ_fault, circ_seed],
                               outputs=[circ_img, circ_state, circ_status])
            circ_reveal_btn.click(_reveal_circuit, inputs=circ_state,
                                  outputs=circ_truth)
            gr.Markdown("**Diagnose an uploaded schematic**")
            with gr.Row():
                diag_img = gr.File(label="circuit image (png/jpg)",
                                   file_types=[".png", ".jpg", ".jpeg"])
                diag_family = gr.Dropdown(
                    choices=["(unknown)", "led", "divider", "rc_filter",
                             "rectifier"], value="(unknown)", label="family hint")
                diag_vlm = gr.Checkbox(
                    value=False, label="use local VLM (moondream2, ~3.7 GB "
                                       "download; optional)")
                diag_btn = gr.Button("Diagnose", variant="primary")
            diag_out = gr.Markdown()
            diag_json = gr.File(label="Diagnosis JSON")
            diag_btn.click(_diagnose_circuit,
                           inputs=[diag_img, diag_family, diag_vlm],
                           outputs=[diag_out, diag_json])
            gr.Markdown("**Build a labelled fault dataset (RQ3)**")
            with gr.Row():
                circ_n = gr.Number(value=20, precision=0, label="how many")
                circ_fams = gr.CheckboxGroup(
                    choices=["led", "divider", "rc_filter", "rectifier"],
                    value=["led", "divider", "rc_filter", "rectifier"],
                    label="families")
                circ_seed2 = gr.Number(value=config.SEED, precision=0, label="seed")
                circ_zip_btn = gr.Button("Generate dataset ZIP")
                circ_zip = gr.File(label="dataset ZIP")
            circ_zip_btn.click(_build_circuit_dataset,
                               inputs=[circ_n, circ_fams, circ_seed2],
                               outputs=[circ_status, circ_zip])

        # ---------------- Network Lab ---------------- #
        with gr.Tab("Network Lab (NET, RQ2/RQ3)"):
            with gr.Row():
                with gr.Column():
                    gr.Markdown("**Generate synthetic faulted topologies**")
                    topo_family = gr.Dropdown(
                        choices=["random", "star", "ring", "mesh", "tree", "bus"],
                        value="random", label="topology")
                    topo_fault = gr.Textbox(value="random", label="fault (or 'random')")
                    topo_seed = gr.Number(value=config.SEED, precision=0, label="seed")
                    topo_gen_btn = gr.Button("Generate topology", variant="primary")
                    topo_status = gr.Markdown()
                with gr.Column():
                    topo_img = gr.Image(label="topology", type="filepath")
                    topo_reveal_btn = gr.Button("Reveal ground-truth fault")
                    topo_truth = gr.JSON(label="ground truth")
            topo_state = gr.State()
            topo_gen_btn.click(_gen_topology,
                               inputs=[topo_family, topo_fault, topo_seed],
                               outputs=[topo_img, topo_state, topo_status])
            topo_reveal_btn.click(_reveal_topology, inputs=topo_state,
                                  outputs=topo_truth)
            gr.Markdown("**Diagnose an uploaded topology** (.graphml or edge-list CSV: u,v)")
            with gr.Row():
                net_file = gr.File(label="topology file",
                                   file_types=[".graphml", ".csv", ".txt"])
                net_gateway = gr.Textbox(value="0", label="gateway node id")
                net_btn = gr.Button("Diagnose", variant="primary")
            net_out = gr.Markdown()
            net_img = gr.Image(label="diagnosis (highlighted)", type="filepath")
            net_json = gr.File(label="Diagnosis JSON")
            net_btn.click(_diagnose_topology, inputs=[net_file, net_gateway],
                          outputs=[net_out, net_img, net_json])
            gr.Markdown("**Build a labelled topology dataset (RQ3)**")
            with gr.Row():
                topo_n = gr.Number(value=20, precision=0, label="how many")
                topo_seed2 = gr.Number(value=config.SEED, precision=0, label="seed")
                topo_zip_btn = gr.Button("Generate dataset ZIP")
                topo_zip = gr.File(label="dataset ZIP")
            topo_zip_btn.click(_build_topology_dataset,
                               inputs=[topo_n, topo_seed2],
                               outputs=[topo_status, topo_zip])

        # ---------------- Embedded Lab ---------------- #
        with gr.Tab("Embedded Lab (EMB)"):
            with gr.Row():
                with gr.Column():
                    gr.Markdown("**Arduino sketch analysis (.ino)**")
                    ino_file = gr.File(label="sketch .ino", file_types=[".ino", ".txt"])
                    ino_btn = gr.Button("Analyse sketch", variant="primary")
                    ino_out = gr.Markdown()
                with gr.Column():
                    gr.Markdown("**Serial-log runtime analysis**")
                    log_file = gr.File(label="serial log (.csv/.txt)",
                                       file_types=[".csv", ".txt"])
                    with gr.Row():
                        log_lo = gr.Textbox(label="valid range min (optional)")
                        log_hi = gr.Textbox(label="valid range max (optional)")
                    log_btn = gr.Button("Analyse log", variant="primary")
                    log_out = gr.Markdown()
            ino_btn.click(_analyze_sketch, inputs=[ino_file],
                          outputs=[ino_out])
            log_btn.click(_analyze_log, inputs=[log_file, log_lo, log_hi],
                          outputs=[log_out])

        # ---------------- Synthetic Studio ---------------- #
        with gr.Tab("Synthetic Studio (RQ3)"):
            gr.Markdown(("Batch-generate seeded synthetic datasets for RQ3 "
                         "substitution experiments. Synthetic samples are "
                         "always labelled and reported separately from your "
                         "own data."))
            with gr.Row():
                stu_families = gr.CheckboxGroup(
                    choices=["circuits", "topologies", "mutants"],
                    value=["circuits", "topologies", "mutants"], label="families")
                stu_n = gr.Number(value=20, precision=0, label="samples per family")
                stu_seed = gr.Number(value=config.SEED, precision=0, label="seed")
                stu_btn = gr.Button("Generate datasets", variant="primary")
            stu_out = gr.Markdown()
            stu_zip = gr.File(label="dataset ZIP")
            stu_btn.click(_generate_studio,
                          inputs=[stu_families, stu_n, stu_seed],
                          outputs=[stu_out, stu_zip])

        gr.Markdown(("AutoLab v0.1.0 - zero-budget open-source stack. "
                     "All verdicts advisory; human review required before any "
                     "academic-integrity action."))
    return demo


def main() -> None:
    import uvicorn

    from autolab.gui.web import create_web_app

    teacher_password = os.environ.get("AUTOLAB_TEACHER_PASSWORD", "")
    if not teacher_password.strip():
        raise RuntimeError(
            "Set AUTOLAB_TEACHER_PASSWORD in your ignored .env file before "
            "starting AutoLab."
        )
    if os.environ.get("AUTOLAB_SHARE", "0") == "1":
        raise RuntimeError(
            "Public Gradio sharing is disabled for the student-submission "
            "portals. Keep AUTOLAB_SHARE=0 to protect student files."
        )
    port = int(os.environ.get("AUTOLAB_PORT", "7860"))
    if not 1 <= port <= 65535:
        raise ValueError("AUTOLAB_PORT must be between 1 and 65535.")
    cookie_secure_value = os.environ.get("AUTOLAB_COOKIE_SECURE", "0").strip()
    if cookie_secure_value not in {"0", "1"}:
        raise ValueError("AUTOLAB_COOKIE_SECURE must be 0 or 1.")
    uvicorn.run(
        create_web_app(
            teacher_password,
            secure_cookies=cookie_secure_value == "1",
        ),
        host="127.0.0.1",
        port=port,
    )


if __name__ == "__main__":
    main()
