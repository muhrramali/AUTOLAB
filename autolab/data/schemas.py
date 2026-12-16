"""Schema contracts for YOUR OWN departmental datasets (primary data source).

AutoLab never fabricates rows, never fills gaps with synthetic data and never
mixes your data with public data without separate reporting. Every loader in
autolab/data/load_local.py validates files against the contracts below and
returns a report describing exactly what was found, what was skipped and what
is missing - so you can fix your files instead of the tool inventing values.

Summary of contracts (full prose version in docs/DATA_CONTRACTS.md):

DOC (essays/reports for AI-text detection, RQ4)
    data/raw/doc/texts/<l1_group>/<text_id>.txt
        One UTF-8 plain-text file per document. File name = document id.
    data/raw/doc/labels.csv
        columns: text_id, label (0 = human, 1 = AI), l1_group (e.g. UR, PA,
        BN, ID ... first language group), source (optional free text)

DOC grading agreement (RQ1)
    data/raw/doc/grades.csv
        columns: text_id, instructor_score (0-100), auto_score (0-100)

CODE (programming labs, RQ1)
    data/raw/code/<task_id>/<student_id>.py
    data/raw/code/<task_id>/tests.py           (one test module per task)
    data/raw/code/grades.csv
        columns: task_id, student_id, instructor_score (0-100)

DATA (data-analysis submissions, RQ1)
    data/raw/data_analysis/<task_id>/<student_id>/result.csv
    data/raw/data_analysis/<task_id>/expected.json
        {"checks": [{"name": ..., "type": "numeric"|"categorical",
                     "key": ..., "expected": ..., "tolerance": ...}]}

EMB (Arduino/embedded, RQ1/RQ2)
    data/raw/emb/sketches/<student_id>/<task_id>.ino
    data/raw/emb/serial_logs/<student_id>/<task_id>.csv or .txt
        (columns time_ms,value or one value per line)

CIRC (circuit diagrams, RQ2)
    data/raw/circ/images/<sample_id>.png
    data/raw/circ/labels.csv
        columns: sample_id, family, fault, fault_component (optional)

NET (network topologies, RQ2)
    data/raw/net/topologies/<sample_id>.graphml   (or .csv edge list: u,v)
    data/raw/net/labels.csv
        columns: sample_id, topology, fault, fault_element (optional)
"""
from __future__ import annotations

# machine-readable minimal contracts: family -> {required files, csv columns}
CONTRACTS = {
    "doc": {
        "files": ["data/raw/doc/labels.csv"],
        "columns": {"labels.csv": ["text_id", "label", "l1_group"]},
        "optional_columns": {"labels.csv": ["source"]},
    },
    "doc_grades": {
        "files": ["data/raw/doc/grades.csv"],
        "columns": {"grades.csv": ["text_id", "instructor_score", "auto_score"]},
        "optional_columns": {},
    },
    "code": {
        "files": ["data/raw/code/grades.csv"],
        "columns": {"grades.csv": ["task_id", "student_id", "instructor_score"]},
        "optional_columns": {},
    },
    "data_analysis": {
        "files": [],
        "columns": {},
        "optional_columns": {},
    },
    "emb": {
        "files": [],
        "columns": {},
        "optional_columns": {},
    },
    "circ": {
        "files": ["data/raw/circ/labels.csv"],
        "columns": {"labels.csv": ["sample_id", "family", "fault"]},
        "optional_columns": {"labels.csv": ["fault_component"]},
    },
    "net": {
        "files": ["data/raw/net/labels.csv"],
        "columns": {"labels.csv": ["sample_id", "topology", "fault"]},
        "optional_columns": {"labels.csv": ["fault_element"]},
    },
}
