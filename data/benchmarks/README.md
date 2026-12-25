# AutoLab benchmark data

This tree is for evaluation corpora, not application uploads. Keep real student
files, portal databases, and downloaded public datasets out of Git. The nested
`.gitignore` excludes local corpus and result directories while keeping schemas,
source metadata, and empty directory markers versioned.

## Layout

```text
data/benchmarks/
  catalog.json             Sources, intended use, and acquisition notes
  schemas/item.schema.json Common provenance/annotation record
  templates/
    text_labels.csv        Human/AI text evaluation and calibration
    detector_scores.csv   Long-form output from each detector
  raw/
    public/                Locally acquired public data; do not redistribute
    consented/              De-identified, approved student material only
  interim/                 Converted files; retain source IDs and lineage
  processed/               Frozen train/calibration/test benchmark inputs
  synthetic/               Generated items with generator and seed metadata
  results/                 Metrics and plots; never treat fixture output as study data
```

Do not place the existing `data/raw/portal` database or its uploads in this
benchmark. Its contents are not a research dataset. Real student work requires
department/supervisor approval, written informed consent, anonymization, access
controls, and a no-redistribution policy before collection or use.

## Text AI-detection evaluation

Copy `templates/text_labels.csv` into a local processed dataset and fill one row
per item. `text_id` must be unique; `label` is `0` for human-written and `1`
for AI-generated text. Use `train`, `calibration`, or `test` in `split`. Keep
sources, generators, prompts, transformations, language group, and license or
access terms in the accompanying manifest. Do not put identifying information
in `l1_group`; use an approved, coarse group code. Leave the group blank when
unknown or not applicable.

Detector score columns in the labels file are optional and named `score_<method>`.
They must be numeric in `[0, 1]`, with higher scores meaning more evidence for
AI generation. Alternatively, put external outputs in the long-form
`templates/detector_scores.csv` shape and pass it with `--scores-csv`. Every
evaluated sample must have a score from each compared method. The report
does not support an accuracy claim if labels, provenance, or an independent
test split are missing.

From the repository root, after installing the project (`python -m pip install
-e .`), run:

```powershell
python -m ml.evaluation.integrity_benchmark data\benchmarks\processed\text_labels.csv --split test --include-repetition-baseline --output-dir data\benchmarks\results\text
```

The command writes `metrics.csv`, `group_fpr.csv`, and `roc_comparison.svg`.
To compare external score files as well, add
`--scores-csv data\benchmarks\processed\detector_scores.csv` to the command.
These are benchmark measurements of the supplied labeled data, not a guarantee
that any method identifies authorship in new student work. The current
repetition signal is included only as a weak baseline and is not an AI detector.

## Recommended research streams

- Text: HC3, M4, RAID, and ArguGPT subsets, subject to each dataset's own terms.
- Code: human code and AI-generated code with generator/provenance recorded;
  use clone pairs separately to test similarity detection.
- Figures: real and generated lab-style images, balanced by task and source.
- Similarity: labeled original/clone pairs with the transformation recorded.
- Lab faults: synthetic mutations with a known seed and expected fault label;
  evaluate these separately from real submissions.

Start with a small, licensed, stratified subset. RAID's project README describes
over ten million documents and adversarial transformations; do not download the
full corpus on a laptop. Fast-DetectGPT's reference implementation uses
multi-billion-parameter language models, so benchmark it only on hardware that
can run its chosen scoring model. A GitHub repository's software license does
not automatically license its data. Check and record the dataset card/terms
before acquisition, and report public, synthetic, and consented results
separately.
