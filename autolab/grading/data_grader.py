"""Data-analysis submission grader (DATA family, RQ1).

A DATA task is defined by an `expected.json` contract:
    {
      "checks": [
        {"name": "mean temperature", "type": "numeric", "key": "mean_temp",
         "expected": 24.6, "tolerance": 0.2},
        {"name": "best model", "type": "categorical", "key": "best_model",
         "expected": "linear"}
      ]
    }
The student submits a CSV whose columns contain the keys. Numeric checks pass
within tolerance; categorical checks match exactly (case-insensitive).
Everything else (missing keys, unparseable values) is reported explicitly -
nothing is guessed or imputed.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def load_expected(expected_path: str | Path) -> list[dict]:
    data = json.loads(Path(expected_path).read_text(encoding="utf-8"))
    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        raise ValueError("expected.json must contain a non-empty 'checks' list")
    for c in checks:
        if "name" not in c or "type" not in c or "key" not in c or "expected" not in c:
            raise ValueError(f"malformed check: {c}")
        if c["type"] == "numeric" and "tolerance" not in c:
            c["tolerance"] = 0.0
    return checks


def grade_result_csv(student_csv: str | Path, expected_path: str | Path) -> dict:
    checks = load_expected(expected_path)
    df = pd.read_csv(student_csv)
    df.columns = [str(c).strip() for c in df.columns]
    row = df.iloc[0] if len(df) else {}

    results, passed = [], 0
    for c in checks:
        key, exp = c["key"], c["expected"]
        if key not in df.columns:
            results.append({"name": c["name"], "status": "MISSING",
                            "message": f"required key '{key}' not in your CSV",
                            "points": 0})
            continue
        try:
            got = row[key]
        except KeyError:
            results.append({"name": c["name"], "status": "MISSING",
                            "message": "no data row", "points": 0})
            continue
        if c["type"] == "numeric":
            try:
                got_val = float(got)
            except (TypeError, ValueError):
                results.append({"name": c["name"], "status": "INVALID",
                                "message": f"'{got}' is not numeric", "points": 0})
                continue
            tol = float(c.get("tolerance", 0.0))
            ok = abs(got_val - float(exp)) <= tol
            passed += ok
            results.append({
                "name": c["name"], "status": "PASS" if ok else "FAIL",
                "message": f"got {got_val}, expected {exp} +/- {tol}",
                "points": 1 if ok else 0})
        elif c["type"] == "categorical":
            ok = str(got).strip().lower() == str(exp).strip().lower()
            passed += ok
            results.append({"name": c["name"], "status": "PASS" if ok else "FAIL",
                            "message": f"got '{got}', expected '{exp}'",
                            "points": 1 if ok else 0})
        else:
            results.append({"name": c["name"], "status": "INVALID-TYPE",
                            "message": f"unknown check type {c['type']}",
                            "points": 0})
    score = round(100.0 * passed / len(checks), 1)
    return {"score_pct": score, "passed": int(passed), "total": len(checks),
            "results": results,
            "feedback": [f"{r['name']}: {r['status']} ({r['message']})"
                         for r in results if r["status"] != "PASS"]}


def feedback_markdown(report: dict) -> str:
    lines = [f"**Score: {report['score_pct']}%** "
             f"({report['passed']}/{report['total']} checks passed)", "",
             "| Check | Status | Detail |", "|---|---|---|"]
    for r in report["results"]:
        lines.append(f"| {r['name']} | {r['status']} | {r['message']} |")
    return "\n".join(lines)
