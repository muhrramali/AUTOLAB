"""Grader tests (RQ1): code grader, data grader, report feedback."""
import json
from pathlib import Path

from autolab.grading import code_grader, data_grader, report_feedback

DEMO = Path(__file__).resolve().parent.parent / "autolab" / "data" / "demo_tasks"


def test_grade_correct_solution():
    code = (DEMO / "voltage_divider" / "solution.py").read_text()
    tests = (DEMO / "voltage_divider" / "tests.py").read_text()
    rep = code_grader.grade_code(code, tests)
    assert rep["total_tests"] == 4
    assert rep["passed"] == 4
    assert rep["score_pct"] == 100.0


def test_grade_buggy_solution():
    buggy = "def voltage_divider(vin, r1, r2):\n    return vin * r1 / (r1 + r2)\n"
    tests = (DEMO / "voltage_divider" / "tests.py").read_text()
    rep = code_grader.grade_code(buggy, tests)
    assert rep["passed"] < rep["total_tests"]
    assert any("FAILED" in f for f in rep["feedback"])
    assert code_grader.feedback_markdown(rep).startswith("**Score: ")


def test_grade_syntax_error():
    rep = code_grader.grade_code("def broken(:\n  pass\n", "import unittest\n")
    assert rep["score_pct"] == 0.0
    assert any("Syntax error" in s["message"] for s in rep["static_checks"])


def test_grade_timeout():
    tests = ("import unittest\nfrom student import f\n"
             "class T(unittest.TestCase):\n"
             "    def test_t(self):\n        self.assertEqual(f(1), 1)\n")
    inf_loop = ("def f(x):\n"
                "    while True:\n        x = x + 1\n    return x\n")
    rep = code_grader.grade_code(inf_loop, tests, timeout=3)
    assert rep["score_pct"] == 0.0
    assert any("TIMEOUT" in r["status"] for r in rep["results"])


def test_missing_required_function_reported():
    tests = ("import unittest\nfrom student import voltage_divider\n"
             "class T(unittest.TestCase):\n"
             "    def test_t(self):\n        self.assertEqual(voltage_divider(2,1,1), 1)\n")
    rep = code_grader.grade_code("def other():\n    return 1\n", tests)
    assert any("'voltage_divider' is missing" in s["message"]
               for s in rep["static_checks"])


def test_data_grader_pass_and_fail():
    csv_p = DEMO / "demo_result.csv"
    exp_p = DEMO / "expected_template.json"
    rep = data_grader.grade_result_csv(csv_p, exp_p)
    assert rep["total"] == 4
    assert rep["passed"] == 4  # demo CSV is designed to pass
    # now break one value
    bad = Path(str(csv_p) + ".bad")
    bad.write_text("mean_voltage,tau_measured,final_voltage,dominant_error_source\n"
                   "9.99,0.49,8.85,capacitor tolerance\n")
    rep2 = data_grader.grade_result_csv(bad, exp_p)
    assert rep2["passed"] == 3
    assert rep2["score_pct"] == 75.0
    assert any("mean output voltage" in f for f in rep2["feedback"])
    bad.unlink()


def test_data_grader_missing_key():
    exp = {"checks": [{"name": "x", "type": "numeric", "key": "k",
                       "expected": 1.0, "tolerance": 0.1}]}
    p = Path("tmp_expected.json")
    p.write_text(json.dumps(exp))
    csvp = Path("tmp_student.csv")
    csvp.write_text("other_col\n1\n")
    rep = data_grader.grade_result_csv(csvp, p)
    assert rep["results"][0]["status"] == "MISSING"
    assert rep["score_pct"] == 0.0
    p.unlink()
    csvp.unlink()


def test_report_feedback():
    text = (DEMO / "demo_report.txt").read_text()
    rep = report_feedback.analyze_report(text)
    assert rep["structure_score_pct"] >= 80  # demo report is well structured
    rep2 = report_feedback.analyze_report("This is a tiny note.")
    assert rep2["structure_score_pct"] < 40
    assert rep2["length_warning"] is not None
    md = report_feedback.feedback_markdown(rep)
    assert "Structural rubric score" in md and "|" in md
