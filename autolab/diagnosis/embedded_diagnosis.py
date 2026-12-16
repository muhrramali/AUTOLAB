"""Arduino / embedded fault diagnosis (EMB family, RQ1/RQ2).

Two deterministic analyzers (explainable, zero-budget):
1. Sketch static analysis (.ino): common beginner faults - missing pinMode,
   blocking delay() in loop(), float equality comparison, missing
   Serial.begin, uninitialised pins.
2. Serial-log runtime analysis: NaN/Inf values, stuck sensor readings,
   out-of-range values, timing gaps (sensor timeouts).
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

# --------------------------------------------------------------------- #
# sketch (.ino) static analysis
# --------------------------------------------------------------------- #
def analyze_ino(code: str) -> list[dict]:
    findings: list[dict] = []
    lines = code.splitlines()
    if "Serial.begin" not in code and "Serial.print" in code:
        findings.append({"severity": "error", "line": None,
                         "message": "Serial.print used but Serial.begin() is "
                                    "missing from setup().",
                         "fix": "Add Serial.begin(9600); in setup()."})
    for i, ln in enumerate(lines, 1):
        m = re.match(r"\s*pinMode\(\s*(\w+)", ln)
        if m:
            continue
    used_pins = set(re.findall(r"digitalWrite\(\s*(\w+)", code)) | set(
        re.findall(r"digitalRead\(\s*(\w+)", code))
    mode_pins = set(re.findall(r"pinMode\(\s*(\w+)", code))
    for p in sorted(used_pins - mode_pins):
        findings.append({"severity": "warning", "line": None,
                         "message": f"Pin '{p}' is written/read but has no pinMode().",
                         "fix": f"Add pinMode({p}, OUTPUT/INPUT); in setup()."})
    # blocking delay in loop()
    in_loop = False
    for i, ln in enumerate(lines, 1):
        if re.match(r"\s*void\s+loop\s*\(", ln):
            in_loop = True
        elif in_loop and re.match(r"\s*void\s+\w+\s*\(", ln):
            in_loop = False
        if in_loop:
            m = re.search(r"delay\s*\(\s*(\d+)\s*\)", ln)
            if m and int(m.group(1)) > 100:
                findings.append({"severity": "warning", "line": i,
                                 "message": f"delay({m.group(1)}) inside loop() "
                                            "blocks the board for "
                                            f"{int(m.group(1))} ms and can miss "
                                            "sensor events.",
                                 "fix": "Use millis()-based timing instead of long delay()."})
    # float equality
    for i, ln in enumerate(lines, 1):
        if re.search(r"if\s*\([^)]*\bfloat\b[^)]*==", ln) or re.search(
                r"==\s*\d+\.\d+", ln):
            findings.append({"severity": "warning", "line": i,
                             "message": "Direct equality comparison with a float; "
                                        "floating point rarely compares exactly equal.",
                             "fix": "Compare with a tolerance: fabs(a-b) < 0.01."})
    if not findings:
        findings.append({"severity": "info", "line": None,
                         "message": "No common embedded faults detected.",
                         "fix": "-"})
    return findings


# --------------------------------------------------------------------- #
# serial-log runtime analysis
# --------------------------------------------------------------------- #
def parse_serial_log(text: str) -> list[tuple[float, float]]:
    """Accept 'time_ms,value', 'time,value' or one bare value per line."""
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = [p for p in re.split(r"[,;\t ]+", line) if p]
        try:
            if len(parts) >= 2:
                rows.append((float(parts[0]), float(parts[1])))
            elif len(parts) == 1:
                rows.append((float(len(rows) * 100), float(parts[0])))
        except ValueError:
            continue  # header or non-numeric line
    return rows


def analyze_serial_log(text: str, value_range: tuple[float, float] | None = None,
                       stuck_run: int = 10, gap_ms: float = 2000.0) -> dict:
    rows = parse_serial_log(text)
    findings: list[dict] = []
    if not rows:
        return {"n_samples": 0, "findings": [{"severity": "error",
                "message": "no numeric samples parsed from the log",
                "fix": "expected lines 'time_ms,value' or one value per line"}]}
    import math
    for t, v in rows:
        if math.isnan(v) or math.isinf(v):
            findings.append({"severity": "error", "line_t": t,
                             "message": f"Non-finite sensor value {v} at t={t:.0f} ms "
                                        "(wiring fault or divide-by-zero in code).",
                             "fix": "Check sensor wiring and guard divisions."})
    if value_range is not None:
        lo, hi = value_range
        for t, v in rows:
            if not (math.isnan(v) or math.isinf(v)) and not (lo <= v <= hi):
                findings.append({"severity": "major", "line_t": t,
                                 "message": f"Value {v} outside expected range "
                                            f"[{lo}, {hi}] at t={t:.0f} ms.",
                                 "fix": "Verify calibration/sensor limits."})
    run_val, run_len, worst = None, 0, 0
    for _, v in rows:
        if v == run_val:
            run_len += 1
            worst = max(worst, run_len)
        else:
            run_val, run_len = v, 1
    if worst >= stuck_run:
        findings.append({"severity": "major",
                         "message": f"Sensor stuck: {worst} identical consecutive "
                                    "readings (disconnected or frozen sensor).",
                         "fix": "Check the sensor data line and pull-up resistor."})
    gaps = [(rows[i][0], rows[i - 1][0]) for i in range(1, len(rows))
            if rows[i][0] - rows[i - 1][0] > gap_ms]
    for t_now, t_prev in gaps[:3]:
        findings.append({"severity": "warning",
                         "message": f"Sampling gap of {t_now - t_prev:.0f} ms after "
                                    f"t={t_prev:.0f} ms (possible blocking code or "
                                    "sensor timeout).",
                         "fix": "Avoid long delay() in the sampling loop."})
    if not findings:
        findings.append({"severity": "info",
                         "message": "No runtime faults detected in the log.",
                         "fix": "-"})
    return {"n_samples": len(rows), "findings": findings}


def findings_markdown(findings: list[dict] | dict) -> str:
    if isinstance(findings, dict):
        findings = findings["findings"]
    lines = ["| Severity | Message | Suggested fix |", "|---|---|---|"]
    for f in findings:
        lines.append(f"| {f['severity']} | {f['message']} | {f['fix']} |")
    return "\n".join(lines)
