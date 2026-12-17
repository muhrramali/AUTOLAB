# AutoLab

**AI-assisted university lab assessment and academic integrity protection - zero-budget, open-source stack (Python / PyTorch / Hugging Face free tiers).**

AutoLab covers six artifact families and four research questions:

| Family | Artifact | Components |
|--------|----------|------------|
| CODE   | programming submissions | unit-test grader + feedback (RQ1), mutation-based buggy programs (RQ3) |
| EMB    | Arduino / embedded | sketch static analysis + serial-log runtime fault detection (RQ1/RQ2) |
| DATA   | data-analysis submissions | result-CSV contract grading (RQ1) |
| DOC    | lab reports & essays | structural rubric feedback (RQ1), AI-text detection ensemble (RQ4) |
| CIRC   | circuit diagrams | synthetic faulty schematics + guided/VLM diagnosis (RQ2/RQ3) |
| NET    | network topologies | synthetic faulted graphs + explainable graph diagnosis (RQ2/RQ3) |

| RQ | Question | Tooling in this repo |
|----|----------|----------------------|
| RQ1 | How closely does automated grading agree with human instructors? | `autolab/grading/`, `run_experiments rq1_grading` (Pearson/Spearman/MAE/RMSE/Cohen's kappa) |
| RQ2 | How reliably are faults diagnosed? | `autolab/diagnosis/`, `run_experiments rq2_diagnosis` |
| RQ3 | Can zero-budget synthetic data substitute scarce departmental data? | `autolab/data/synthetic/`, `run_experiments rq3_synthetic` |
| RQ4 | How fairly does AI-text detection treat non-native English writers? | `autolab/detection/` + `autolab/evaluation/fairness.py` (FPR@TPR per L1 group) |

## Fairness-first integrity protocol (non-negotiable)

Commercial detectors disproportionately flag non-native English writers
(Liang et al., *Patterns* 2023: over 61% of human TOEFL essays flagged on
average, worst detector above 90%). AutoLab therefore:

1. runs **Fast-DetectGPT** (Bao et al., ICLR 2024) **+ Binoculars** (Hans
   et al., ICML 2024) as an ensemble;
2. **calibrates thresholds on YOUR students' writing** before any verdict;
3. **abstains** ("Inconclusive - human review required") when detectors disagree;
4. reports **FPR@TPR per L1 group** so bias is measured, not assumed;
5. **never issues automated penalties** - every verdict is advisory.

## Quick start (local VS Code)

```powershell
cd D:\7TH SEM\FYP\AUTOLAB-Project\AutoLab
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
pip install -e .
python scripts/check_env.py
python -m pytest tests -q
autolab-gui
```

The GUI is served locally at `http://127.0.0.1:7860`.

## Quick start (Google Colab)

1. Upload the `AutoLab` folder as `AutoLab.zip` to your Google Drive.
2. Open `notebooks/AutoLab_Colab.ipynb` in Colab (Runtime: GPU recommended, works on free T4).
3. Follow the notebook cells: install, verify, launch the GUI. Set
   `AUTOLAB_SHARE=1` only if a public Gradio link is required.

Minimal usage without the GUI:

```bash
# generate a seeded synthetic dataset batch (RQ3)
python scripts/generate_synthetic.py --families circuits,topologies,mutants --n 30 --seed 42

# calibrate detectors on your labelled student writing (RQ4) - REQUIRED before real verdicts
python scripts/calibrate_detectors.py --csv data/raw/doc/calibration.csv --group-col l1_group

# fairness report: FPR@TPR per L1 group
python -m autolab.evaluation.run_experiments rq4_fairness --csv results/scores.csv --higher-is-ai
```

## The GUI (python -m autolab.gui.app)

| Tab | What it does |
|-----|--------------|
| Home | environment check, calibration status, quick start |
| AI Text Detection (RQ4) | paste/upload text -> Fast-DetectGPT + Binoculars scores, ensemble verdict with abstain, fairness warnings, JSON report |
| Fairness (RQ4) | scores CSV -> FPR@TPR per L1 group, per-group AUROC table, ROC-by-group plot; synthetic demo included for pipeline testing |
| Code Grader (RQ1) | student .py + tests -> per-test pass/fail, score %, targeted feedback |
| Data Grader (RQ1) | result CSV + expected.json contract -> per-check scoring |
| Report Feedback (RQ1) | structural rubric analysis (sections, quantitative evidence, figure references) |
| Circuit Lab (CIRC) | generate faulty schematics (10 faults x 4 families), reveal ground truth, guided checklist + optional local VLM (moondream2) diagnosis, dataset ZIP builder |
| Network Lab (NET) | generate faulted topologies (5 topologies x 5 faults), upload GraphML/edge-list -> explainable diagnosis with highlighted figure, dataset ZIP builder |
| Embedded Lab (EMB) | .ino static analysis (pinMode, blocking delay, float equality) + serial-log fault detection (NaN, stuck sensor, spikes, sampling gaps) |
| Synthetic Studio (RQ3) | batch-generate all three synthetic families with manifest + ZIP |

## Project structure

```
AutoLab/
  .vscode/                  # VS Code settings, tasks, and launch configurations
  autolab/
    config.py                 # paths, seeds, detector presets, calibration I/O
    data/
      schemas.py              # data contracts for YOUR datasets
      load_local.py           # validating loaders (never fabricate)
      public_datasets.py      # HC3/M4/ArguGPT/ICNALE helpers (supplements)
      demo_tasks/             # bundled demo task + templates
      synthetic/
        circuits.py           # schemdraw faulty circuits (CIRC)
        topologies.py         # networkx faulted topologies (NET)
        code_mutants.py       # AST mutation verified-buggy programs (CODE)
    detection/
      fast_detect_gpt.py      # Fast-DetectGPT (ICLR 2024)
      binoculars.py           # Binoculars (ICML 2024)
      ensemble.py             # ensemble + abstain protocol
      calibrate.py            # threshold calibration + per-group FPR
    grading/
      code_grader.py          # subprocess unit-test runner + feedback
      data_grader.py          # expected.json contract grading
      report_feedback.py      # structural rubric baseline
    diagnosis/
      circuit_diagnosis.py    # guided checklist + optional VLM
      network_diagnosis.py    # explainable graph fault localization
      embedded_diagnosis.py   # .ino + serial-log analyzers
    evaluation/
      metrics.py              # AUROC, FPR@TPR, kappa, correlations (in-repo, auditable)
      fairness.py             # RQ4 per-L1-group fairness reports + ROC plots
      run_experiments.py      # CLI runners for RQ1-RQ4
    gui/app.py                # the Gradio application
  notebooks/
    AutoLab_Colab.ipynb       # one-click Colab notebook
  scripts/                    # CLI tools; Colab setup is in scripts/colab/
  tests/                      # offline tests incl. detector math with fake LMs
  docs/
    DATA_CONTRACTS.md         # schemas for your departmental data
    prompts/                  # project/master prompt references
    research/                 # thesis, strategy, abstract, and dataset references
  results/                    # generated outputs and demo artifacts
  data/raw/                   # YOUR private datasets go here
  models/                     # calibration and model cache (git-ignored)
```

## Detector models (all free)

| Preset | Fast-DetectGPT (condition/scoring/reference) | Binoculars (performer/observer) | Fits free Colab T4 |
|--------|----------------------------------------------|---------------------------------|--------------------|
| light (default) | gpt2 / gpt2-medium / gpt2 | gpt2 / gpt2-medium | yes (CPU ok) |
| paper | gpt2 / gpt2-xl / gpt2 | gpt2 / gpt2-large | yes, slower |

**Thresholds are never hard-coded.** Without `models/calibration.json` the
GUI refuses to issue verdicts (scores only). Rough "demo" thresholds exist
behind an explicit checkbox for interface testing only.

## Using YOUR data (primary source)

See `docs/DATA_CONTRACTS.md`. Loaders validate and report; they never
impute. Your-data results and public/synthetic-data results are always
reported separately by the experiment runners.

## Reproducibility

Every generator and evaluator takes a seed (default 42, see
`autolab/config.py`). Tests run without network access. The only
non-deterministic component is HF model download caching.

## Honest limitations

- The code grader runs student code in a subprocess with a timeout but is
  **not a security sandbox** - only run tests you wrote or reviewed.
- Fast-DetectGPT hyperparameters (n_samples=10, max_length=256 light) are
  conservative free-tier choices, not the paper's exact configuration;
  calibrate thresholds on local data regardless.
- Report-feedback grading is a transparent heuristic baseline by design -
  the interpretable reference point for learned graders, not a replacement
  for instructor judgement.
- Detector verdicts are advisory. Human review is required before ANY
  academic-integrity action.

## References

- Bao, G. et al. *Fast-DetectGPT: Efficient Zero-Shot Detection of LLM-Generated Text via Conditional Probability Curvature.* ICLR 2024 (arXiv:2310.05130).
- Hans, A. et al. *Spotting AI's Touch: Identifying LLM-Generated Text through Intrinsic Context-Contrast* (Binoculars). ICML 2024 (arXiv:2401.12070).
- Liang, W. et al. *GPT detectors are biased against non-native English writers.* Patterns 4(7), 2023.
- Mitchell, E. et al. *DetectGPT: Zero-Shatch Machine-Generated Text Detection...* ICML 2023.
