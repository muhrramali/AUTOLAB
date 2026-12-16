"""Loaders and validators for YOUR OWN departmental datasets.

Design rules (from the project master prompt):
1. Your data is the PRIMARY source; public datasets are supplements only.
2. Nothing is ever fabricated, imputed or silently dropped: every loader
   returns a ValidationReport stating exactly what was found, skipped, and
   why. If a required file/column is missing, the loader says so instead of
   guessing.
3. Your data and public data are always reported separately.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from autolab import config
from autolab.data.schemas import CONTRACTS


@dataclass
class ValidationReport:
    family: str
    ok: bool = False
    found: dict = field(default_factory=dict)   # what was found (name -> count/path)
    skipped: list = field(default_factory=list) # list[str] human-readable skip reasons
    missing: list = field(default_factory=list) # list[str] human-readable missing items
    errors: list = field(default_factory=list)  # list[str] validation errors

    def summary(self) -> str:
        lines = [f"[{self.family}] validation {'PASSED' if self.ok else 'FAILED'}"]
        for k, v in self.found.items():
            lines.append(f"  found   : {k} -> {v}")
        for m in self.missing:
            lines.append(f"  missing : {m}")
        for s in self.skipped:
            lines.append(f"  skipped : {s}")
        for e in self.errors:
            lines.append(f"  error   : {e}")
        return "\n".join(lines) if len(lines) > 1 else f"[{self.family}] nothing found"


def _check_csv(csv_path: Path, required: list[str], optional: list[str],
               report: ValidationReport) -> pd.DataFrame | None:
    if not csv_path.exists():
        try:
            shown = str(csv_path.relative_to(config.ROOT))
        except ValueError:
            shown = str(csv_path)
        report.missing.append(f"{shown} (file not found)")
        return None
    try:
        df = pd.read_csv(csv_path)
    except Exception as exc:  # noqa: BLE001 - report, never crash the GUI
        report.errors.append(f"{csv_path.name}: unreadable CSV ({exc})")
        return None
    lower = {c.lower().strip(): c for c in df.columns}
    for col in required:
        if col not in lower:
            report.errors.append(f"{csv_path.name}: missing required column '{col}'")
    if report.errors:
        return None
    df = df.rename(columns={v: k for k, v in lower.items()})
    report.found[f"{csv_path.name}"] = f"{len(df)} rows, columns={list(df.columns)}"
    return df


def load_doc_texts() -> tuple[pd.DataFrame, ValidationReport]:
    """Load DOC-family documents + labels (RQ4). Returns (labels_df, report).

    Document bodies are read lazily by text_id from
    data/raw/doc/texts/<l1_group>/<text_id>.txt to keep memory bounded.
    """
    rep = ValidationReport("doc")
    labels_csv = config.RAW_DIR / "doc" / "labels.csv"
    df = _check_csv(labels_csv, CONTRACTS["doc"]["columns"]["labels.csv"],
                    CONTRACTS["doc"]["optional_columns"]["labels.csv"], rep)
    texts_dir = config.RAW_DIR / "doc" / "texts"
    if df is None:
        rep.missing.append("Run 'python -m autolab.data.load_local --create doc' "
                           "to create the empty folder template.")
        return pd.DataFrame(), rep
    if not texts_dir.exists():
        rep.missing.append("data/raw/doc/texts/ folder not found")
    else:
        n_txt = len(list(texts_dir.rglob("*.txt")))
        rep.found["text files"] = f"{n_txt} .txt files under {texts_dir.name}/"
        ids_on_disk = {p.stem for p in texts_dir.rglob("*.txt")}
        ids_in_csv = set(df["text_id"].astype(str))
        orphan = ids_in_csv - ids_on_disk
        if orphan:
            rep.skipped.append(
                f"{len(orphan)} label rows have no matching .txt file "
                f"(first few: {sorted(orphan)[:5]})")
    rep.ok = not rep.errors
    return df, rep


def load_code_task(task_id: str) -> tuple[dict, ValidationReport]:
    """Load one CODE task: all student submissions + the task test module."""
    rep = ValidationReport(f"code/{task_id}")
    task_dir = config.RAW_DIR / "code" / task_id
    if not task_dir.exists():
        rep.missing.append(f"data/raw/code/{task_id}/ not found")
        return {}, rep
    tests = task_dir / "tests.py"
    if tests.exists():
        rep.found["tests.py"] = str(tests)
    else:
        rep.missing.append(f"data/raw/code/{task_id}/tests.py not found")
    subs = {}
    for py in sorted(task_dir.glob("*.py")):
        if py.name == "tests.py":
            continue
        subs[py.stem] = py.read_text(encoding="utf-8", errors="replace")
    rep.found["submissions"] = f"{len(subs)} .py files"
    rep.ok = tests.exists() and bool(subs)
    return {"tests": tests.read_text(encoding="utf-8", errors="replace") if tests.exists() else "",
            "submissions": subs}, rep


def load_circ_labels() -> tuple[pd.DataFrame, ValidationReport]:
    rep = ValidationReport("circ")
    df = _check_csv(config.RAW_DIR / "circ" / "labels.csv",
                    CONTRACTS["circ"]["columns"]["labels.csv"],
                    CONTRACTS["circ"]["optional_columns"]["labels.csv"], rep)
    img_dir = config.RAW_DIR / "circ" / "images"
    if img_dir.exists():
        n = len(list(img_dir.glob("*.png")) + list(img_dir.glob("*.jpg")))
        rep.found["images"] = f"{n} images"
    else:
        rep.missing.append("data/raw/circ/images/ not found")
    rep.ok = df is not None and img_dir.exists()
    return (df if df is not None else pd.DataFrame()), rep


def load_net_labels() -> tuple[pd.DataFrame, ValidationReport]:
    rep = ValidationReport("net")
    df = _check_csv(config.RAW_DIR / "net" / "labels.csv",
                    CONTRACTS["net"]["columns"]["labels.csv"],
                    CONTRACTS["net"]["optional_columns"]["labels.csv"], rep)
    topo_dir = config.RAW_DIR / "net" / "topologies"
    if topo_dir.exists():
        n = len(list(topo_dir.glob("*.graphml")) + list(topo_dir.glob("*.csv")))
        rep.found["topologies"] = f"{n} files"
    else:
        rep.missing.append("data/raw/net/topologies/ not found")
    rep.ok = df is not None and topo_dir.exists()
    return (df if df is not None else pd.DataFrame()), rep


_TEMPLATES = {
    "doc": {
        "labels.csv": "text_id,label,l1_group,source\n"
                      "doc_001,0,UR,exam_2024\n"
                      "doc_002,1,PA,chatgpt_v3.5\n",
        "texts/PLACEHOLDER.txt": "Replace this file with real student documents.\n",
    },
    "circ": {"labels.csv": "sample_id,family,fault,fault_component\n"
                           "circ_001,led,reversed_diode,D1\n"},
    "net": {"labels.csv": "sample_id,topology,fault,fault_element\n"
                          "net_001,star,cut_link,edge_0_1\n"},
}


def create_template(family: str) -> list[Path]:
    """Create the empty folder/file template for one family. Never fills data."""
    made = []
    base = config.RAW_DIR / family
    if family == "doc":
        for rel, content in _TEMPLATES["doc"].items():
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_text(content, encoding="utf-8")
                made.append(p)
    elif family in _TEMPLATES:
        for rel, content in _TEMPLATES[family].items():
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_text(content, encoding="utf-8")
                made.append(p)
    elif family == "code":
        (base / "example_task").mkdir(parents=True, exist_ok=True)
        (base / "example_task" / "tests.py").write_text(
            "import unittest\n\n\nclass TestExample(unittest.TestCase):\n"
            "    def test_placeholder(self):\n        self.assertTrue(True)\n",
            encoding="utf-8")
        made.append(base / "example_task" / "tests.py")
    else:
        raise ValueError(f"unknown family '{family}'")
    return made


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Validate/create your local datasets")
    ap.add_argument("--check", nargs="*", default=["doc", "circ", "net"],
                    help="families to validate")
    ap.add_argument("--create", help="create folder template for one family")
    args = ap.parse_args()
    if args.create:
        for p in create_template(args.create):
            print("created", p.relative_to(config.ROOT))
    for fam in args.check:
        if fam == "doc":
            _, r = load_doc_texts()
        elif fam == "circ":
            _, r = load_circ_labels()
        elif fam == "net":
            _, r = load_net_labels()
        else:
            print(f"(no validator for '{fam}')")
            continue
        print(r.summary())
