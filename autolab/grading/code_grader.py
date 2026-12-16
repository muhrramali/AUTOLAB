"""Automated programming-lab grader (CODE family, RQ1).

How it grades
-------------
1. The student's Python file and a unit-test module are written to a
   temporary directory and the tests are executed with `python -m unittest`
   in a subprocess (timeout enforced). The test module must import the
   student's code as `from student import ...` - see the bundled demo task.
2. Per-test results are parsed from unittest's verbose output.
3. Static checks (syntax validity, required functions, hardcoded-output
   smell) add diagnostic feedback.
4. The final score is the test pass rate; feedback text explains every
   failure so the student knows what to fix.

Security note: the subprocess runs on YOUR machine/Colab runtime with a
timeout but without a full OS sandbox. Only run tests you wrote or reviewed.
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
import tempfile
from pathlib import Path

_TEST_MODULE = "test_student.py"


def _required_functions(tests_code: str) -> list[str]:
    """Function names the test module imports from the student module."""
    names = []
    try:
        tree = ast.parse(tests_code)
    except SyntaxError:
        return names
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "student":
            names.extend(a.name for a in node.names)
    return names


def _static_checks(code: str, required: list[str]) -> list[dict]:
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [{"severity": "error", "message":
                 f"Syntax error at line {exc.lineno}: {exc.msg}"}]
    defined = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    for fn in required:
        if fn not in defined:
            findings.append({"severity": "error",
                             "message": f"Required function '{fn}' is missing."})
    if re.search(r"assert\s+True\s*#|pass\s*#", code):
        findings.append({"severity": "warning",
                         "message": "Possible placeholder code (pass/assert with "
                                    "comment) detected."})
    return findings


def grade_code(student_code: str, tests_code: str, timeout: int = 10) -> dict:
    """Run the student's code against the tests; return a grading report."""
    required = _required_functions(tests_code)
    static = _static_checks(student_code, required)

    results: list[dict] = []
    ran = False
    stderr_tail = ""
    with tempfile.TemporaryDirectory(prefix="autolab_grade_") as td:
        tdp = Path(td)
        (tdp / "student.py").write_text(student_code, encoding="utf-8")
        (tdp / _TEST_MODULE).write_text(tests_code, encoding="utf-8")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "-v", "-b",
                 _TEST_MODULE.replace(".py", "")],
                cwd=td, capture_output=True, text=True, timeout=timeout)
            out, err = proc.stdout, proc.stderr
            ran = True
        except subprocess.TimeoutExpired:
            results.append({"name": "(runner)", "status": "TIMEOUT",
                            "message": f"Tests did not finish within {timeout}s "
                                       "(possible infinite loop)."})
            out, err = "", ""
        stderr_tail = (err or out)[-2000:]

    if ran:
        # unittest writes verbose results to stderr; combine for parsing
        combined = out + "\n" + err
        # verbose lines: "test_basic (test_student.TestVDiv.test_basic) ... ok"
        for m in re.finditer(
                r"^(\w+)\s*\(([^)]+)\)\s*\.\.\.\s*(ok|FAIL|ERROR|skipped)",
                combined, re.MULTILINE):
            results.append({"name": m.group(1), "status": m.group(3),
                            "message": ""})
        # failure details: "FAIL: test_x (cls)" followed by traceback
        detail = {}
        cur = None
        for line in err.splitlines():
            fm = re.match(r"^(FAIL|ERROR):\s+(\w+)", line)
            if fm:
                cur = fm.group(2)
                detail[cur] = []
            elif cur and line.strip():
                detail[cur].append(line)
        for r in results:
            if r["name"] in detail:
                lines = detail[r["name"]]
                r["message"] = lines[1].strip() if len(lines) > 1 else (
                    lines[0].strip() if lines else "")

    total = len(results)
    passed = sum(1 for r in results if r["status"] == "ok")
    score = round(100.0 * passed / total, 1) if total else 0.0

    feedback = []
    for r in results:
        if r["status"] == "ok":
            continue
        msg = f" - {r['message']}" if r["message"] else ""
        if r["status"] == "FAIL":
            feedback.append(f"Test '{r['name']}' FAILED{msg}. Compare your "
                            "logic with the task specification.")
        elif r["status"] == "ERROR":
            feedback.append(f"Test '{r['name']}' raised an error{msg}.")
        else:
            feedback.append(f"Runner issue in '{r['name']}': {r['status']} {msg}")
    for s in static:
        if s["severity"] == "error":
            feedback.append(s["message"])

    return {
        "passed": passed,
        "total_tests": total,
        "score_pct": score,
        "results": results,
        "static_checks": static,
        "feedback": feedback,
        "stderr_tail": stderr_tail,
    }


def feedback_markdown(report: dict) -> str:
    lines = [
        f"**Score: {report['score_pct']}%** "
        f"({report['passed']}/{report['total_tests']} tests passed)",
        "",
    ]
    if report["results"]:
        lines.append("| Test | Status |")
        lines.append("|---|---|")
        for r in report["results"]:
            icon = "PASS" if r["status"] == "ok" else r["status"]
            lines.append(f"| {r['name']} | {icon} |")
        lines.append("")
    if report["feedback"]:
        lines.append("**Feedback**")
        lines.extend(f"- {f}" for f in report["feedback"])
    elif report["total_tests"]:
        lines.append("All tests passed. Well done.")
    for s in report["static_checks"]:
        if s["severity"] == "warning":
            lines.append(f"- Note: {s['message']}")
    return "\n".join(lines)


def grade_file(student_path: str | Path, tests_path: str | Path,
               timeout: int = 10) -> dict:
    return grade_code(Path(student_path).read_text(encoding="utf-8",
                                                   errors="replace"),
                      Path(tests_path).read_text(encoding="utf-8",
                                                 errors="replace"),
                      timeout=timeout)
