# Data contracts for YOUR departmental datasets

Your own data is the PRIMARY source for every experiment. Public datasets
(HC3, M4, ICNALE, ...) and synthetic generators are supplements and are
always reported separately. Loaders validate files against these contracts
and report exactly what is found/missing - AutoLab never invents, imputes
or silently drops rows.

Create the empty folder templates automatically:

```bash
python -m autolab.data.load_local --create doc
python -m autolab.data.load_local --create circ
python -m autolab.data.load_local --create net
```

---

## DOC - essays/reports for AI-text detection (RQ4)

```
data/raw/doc/
  labels.csv
  texts/
    UR/  doc_001.txt
    PA/  doc_002.txt
    BN/  doc_003.txt ...
```

`labels.csv` columns (case-insensitive):

| column    | required | meaning                                            |
|-----------|----------|----------------------------------------------------|
| text_id   | yes      | matches the .txt file name (without extension)     |
| label     | yes      | 0 = human-written, 1 = AI-generated                |
| l1_group  | yes      | writer's first-language group (ICNALE code or your own coding); can be empty for AI rows |
| source    | no       | free text (e.g. `exam_2024`, `chatgpt_35`)         |

Detector calibration CSV (scripts/calibrate_detectors.py): same idea but with
a `text` column containing the raw text:
`text_id, text, label, l1_group`.

## DOC/CODE/DATA grading agreement (RQ1)

```
data/raw/doc/grades.csv
```
`text_id, instructor_score (0-100), auto_score (0-100)` - used by
`python -m autolab.evaluation.run_experiments rq1_grading --csv ...`
(Pearson/Spearman/MAE/RMSE/kappa).

```
data/raw/code/<task_id>/<student_id>.py      student submissions
data/raw/code/<task_id>/tests.py             one unittest module per task
data/raw/code/grades.csv                     task_id, student_id, instructor_score
```

```
data/raw/data_analysis/<task_id>/<student_id>/result.csv
data/raw/data_analysis/<task_id>/expected.json
```
`expected.json` = `{"checks": [{"name", "type": "numeric"|"categorical",
"key", "expected", "tolerance"}]}` (see
`autolab/data/demo_tasks/expected_template.json`).

## EMB - Arduino/embedded (RQ1/RQ2)

```
data/raw/emb/sketches/<student_id>/<task_id>.ino
data/raw/emb/serial_logs/<student_id>/<task_id>.csv    # time_ms,value
```

## CIRC - circuit diagrams (RQ2)

```
data/raw/circ/images/circ_001.png ...
data/raw/circ/labels.csv
```
`labels.csv`: `sample_id, family (led|divider|rc_filter|rectifier), fault
(one of the catalogue in autolab/data/synthetic/circuits.py), fault_component`.

## NET - network topologies (RQ2)

```
data/raw/net/topologies/net_001.graphml      # or edge-list CSV: u,v
data/raw/net/labels.csv
```
`labels.csv`: `sample_id, topology (star|ring|mesh|tree|bus), fault, fault_element`.

---

## Synthetic data policy (RQ3)

`autolab.data.synthetic` generates labelled faulty circuits, faulted
topologies and verified code mutants. Synthetic samples:

1. are always written under `data/synthetic/` with a manifest.json,
2. carry an explicit fault/ground-truth label,
3. are NEVER mixed into your departmental results - every experiment
   runner reports "my data" and "synthetic/public data" separately.
