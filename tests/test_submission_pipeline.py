from autolab.data.portal_store import PortalStore
from autolab.services.submission_pipeline import run_submission_pipeline


def test_pipeline_runs_report_baseline_and_cites_teacher_reference(tmp_path):
    store = PortalStore(tmp_path / "portal")
    reference = tmp_path / "manual.txt"
    reference.write_text(
        "Voltage divider experiments measure output voltage and resistor values.",
        encoding="utf-8",
    )
    assignment_id = store.create_assignment(
        title="Voltage divider report",
        course="Circuits",
        family="DOC",
        instructions="Explain measured voltage and results.",
        rubric="Include objective, method, results, discussion, and conclusion.",
        published=True,
        reference_uploads=[reference],
    )
    report = tmp_path / "report.txt"
    report.write_text(
        "Objective: measure a voltage divider. Equipment: resistors. "
        "Method: built the circuit. Results: 5 V and 2 V. "
        "Figure 1 shows the setup. Discussion compares values. "
        "Conclusion: the output is lower.",
        encoding="utf-8",
    )
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[report],
    )

    result = run_submission_pipeline(store, submission_id)

    assert result["status"] == "ready_for_teacher_review"
    assert result["human_review_required"] is True
    assert result["automated_score"] is None
    assert result["artifacts"][0]["analysis"]["type"] == "structural_report_baseline"
    assert result["retrieval"]["citations"][0]["source"] == "manual.txt"
    saved = store.get_submission_analysis(submission_id)
    assert saved["status"] == result["status"]


def test_pipeline_parses_student_code_without_executing_it(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = store.create_assignment(
        title="Python task",
        course="Programming",
        family="CODE",
        instructions="Submit Python source.",
        rubric="Check source structure.",
        published=True,
    )
    marker = tmp_path / "should-not-exist.txt"
    source = tmp_path / "solution.py"
    source.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('executed')\n",
        encoding="utf-8",
    )
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[source],
    )

    result = run_submission_pipeline(store, submission_id)

    assert result["artifacts"][0]["analysis"]["syntax_valid"] is True
    assert "never executed" in result["artifacts"][0]["analysis"]["note"]
    assert not marker.exists()


def test_pipeline_runs_embedded_serial_log_analyzer(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = store.create_assignment(
        title="Sensor lab",
        course="Embedded systems",
        family="EMB",
        instructions="Upload serial measurements.",
        rubric="Review sensor stability.",
        published=True,
    )
    log = tmp_path / "serial.csv"
    log.write_text("time_ms,value\n0,1.0\n100,1.0\n", encoding="utf-8")
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[log],
    )

    result = run_submission_pipeline(store, submission_id)

    assert result["artifacts"][0]["analysis"]["type"] == "embedded_serial_log"
    assert result["artifacts"][0]["analysis"]["result"]["n_samples"] == 2


def test_local_qwen_mode_uses_pdf_ocr_rubric_and_retrieved_references(
    tmp_path, monkeypatch
):
    from autolab.services import local_qwen

    store = PortalStore(tmp_path / "portal")
    rubric = tmp_path / "LAB RUBRICS.txt"
    rubric.write_text("Results and discussion are assessed from 1 to 4.", encoding="utf-8")
    manual = tmp_path / "lab-manual.txt"
    manual.write_text(
        "Compare measured output voltage with the expected theory.",
        encoding="utf-8",
    )
    assignment_id = store.create_assignment(
        title="Scanned lab report",
        course="Circuits",
        family="DOC",
        instructions="Compare the measured results with theory.",
        rubric="",
        published=True,
        reference_uploads=[rubric, manual],
    )
    report = tmp_path / "scan.pdf"
    report.write_bytes(b"mock PDF input")
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[report],
    )
    captured = {}

    def fake_ocr(path):
        assert path.suffix == ".pdf"
        return {
            "text": "[Page 1]\nResults: output voltage was 2 V.",
            "provider": "RapidOCR (local)",
            "page_count": 1,
            "pages_processed": 1,
            "ocr_pages": 1,
            "notes": [],
        }

    def fake_review(
        report_text,
        rubric_text,
        instructions,
        *,
        model=local_qwen.DEFAULT_REVIEW_MODEL,
        reference_context="",
    ):
        captured.update(
            report=report_text,
            rubric=rubric_text,
            instructions=instructions,
            model=model,
            reference_context=reference_context,
        )
        return {
            "provider": "Ollama (local)",
            "model": model,
            "summary": "Advisory review.",
            "criteria": [{
                "criterion": "Results",
                "suggested_level": 3,
                "evidence": "[Page 1] output voltage was 2 V",
                "rationale": "A measured result is stated.",
            }],
            "strengths": [],
            "improvements": [],
            "uncertainties": [],
            "human_review_required": True,
            "score_awarded": None,
            "segments_reviewed": 1,
        }

    monkeypatch.setattr(local_qwen, "extract_pdf_with_rapidocr", fake_ocr)
    monkeypatch.setattr(local_qwen, "review_report_with_qwen", fake_review)

    result = run_submission_pipeline(
        store,
        submission_id,
        use_local_qwen=True,
        qwen_model="qwen3:4b",
    )

    assert result["status"] == "ready_for_teacher_review"
    assert result["automated_score"] is None
    assert result["local_qwen_review"]["status"] == "completed"
    assert captured["model"] == "qwen3:4b"
    assert result["artifacts"][0]["ocr"]["pages_ocr"] == 1
    assert "output voltage was 2 V" in captured["report"]
    assert "Results and discussion" in captured["rubric"]
    assert "Compare the measured results" in captured["instructions"]
    assert "[Source: lab-manual.txt; chunk " in captured["reference_context"]
    assert "expected theory" in captured["reference_context"]
    assert any(
        citation["source"] == "lab-manual.txt"
        for citation in result["retrieval"]["citations"]
    )


def test_qwen_review_validates_rubric_levels():
    import json

    import pytest

    from autolab.services.local_qwen import LocalAnalysisError, _parse_review

    response = {
        "summary": "Review summary.",
        "criteria": [{
            "criterion": "Results",
            "suggested_level": "3",
            "evidence": "[Page 1] 2 V",
            "rationale": "A measured value is present.",
        }],
        "strengths": [],
        "improvements": [],
        "uncertainties": [],
    }

    review = _parse_review(json.dumps(response))
    assert review["criteria"][0]["suggested_level"] == 3
    assert review["human_review_required"] is True
    assert review["score_awarded"] is None

    response["criteria"][0]["suggested_level"] = "5"
    with pytest.raises(LocalAnalysisError, match="outside the 1-4 scale"):
        _parse_review(json.dumps(response))


def test_qwen_review_requests_complete_structured_json(monkeypatch):
    import json

    from autolab.services import local_qwen

    response = {
        "summary": "Review summary.",
        "criteria": [{
            "criterion": "Results",
            "suggested_level": 3,
            "evidence": "[Page 1] 2 V",
            "rationale": "A measured value is present.",
        }],
        "strengths": [],
        "improvements": [],
        "uncertainties": [],
    }
    captured = {}

    def fake_chat(model, messages, **options):
        captured.update(options)
        return json.dumps(response)

    monkeypatch.setattr(local_qwen, "_chat", fake_chat)

    review = local_qwen.review_report_with_qwen(
        "[Page 1] Results: 2 V.",
        "Results are assessed from 1 to 4.",
        "Compare results with theory.",
    )

    assert captured["json_schema"] == local_qwen.REVIEW_RESPONSE_SCHEMA
    assert review["criteria"][0]["suggested_level"] == 3
    assert review["score_awarded"] is None


def test_qwen_review_merges_segments_without_resolving_conflicting_levels(
    monkeypatch,
):
    from autolab.services import local_qwen

    calls = []

    def fake_review_chunk(chunk, rubric, instructions, model, reference_context=""):
        calls.append(chunk)
        level = 2 if len(calls) == 1 else 3
        page = len(calls)
        return {
            "summary": f"Segment {page}.",
            "criteria": [{
                "criterion": "Results",
                "suggested_level": level,
                "evidence": f"[Page {page}] measured result",
                "rationale": f"Segment {page} has a result.",
            }],
            "strengths": [],
            "improvements": [],
            "uncertainties": [],
        }

    monkeypatch.setattr(local_qwen, "_review_chunk", fake_review_chunk)

    review = local_qwen.review_report_with_qwen(
        "x" * 10_001,
        "Results are assessed from 1 to 4.",
        "Compare results with theory.",
    )

    assert len(calls) == 2
    assert review["segments_reviewed"] == 2
    assert review["criteria"][0]["suggested_level"] is None
    assert "[Page 1] measured result | [Page 2] measured result" == (
        review["criteria"][0]["evidence"]
    )
    assert any("conflicting levels" in item for item in review["uncertainties"])
    assert review["human_review_required"] is True
    assert review["score_awarded"] is None


def test_automatic_grade_uses_weighted_rubric_and_can_release(
    tmp_path, monkeypatch
):
    import json

    from autolab.detection import ensemble
    from autolab.gui.portals import _run_automatic_grading
    from autolab.services import report_grader

    store = PortalStore(tmp_path / "portal")
    criteria = [
        {
            "criterion": "Results",
            "max_points": 100,
            "description": "Report the measured output with units.",
        }
    ]
    assignment_id = store.create_assignment(
        title="Voltage report",
        course="Circuits",
        family="DOC",
        instructions="Report and explain the measured output.",
        rubric="Use the measured voltage.",
        grading_rubric_json=json.dumps(criteria),
        automatic_grading=True,
        auto_release=True,
        published=True,
    )
    report = tmp_path / "report.txt"
    report.write_text(
        "Results: the measured output was exactly 2.5 V.",
        encoding="utf-8",
    )
    submission_id, token = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[report],
    )

    def fake_grade(*args, **kwargs):
        return {
            "summary": "The measured output is reported.",
            "criteria": [
                {
                    "criterion": "Results",
                    "max_points": 100.0,
                    "awarded_points": 84.0,
                    "evidence": "2.5 V",
                    "rationale": "A measured output with units is provided.",
                    "needs_review": False,
                }
            ],
            "strengths": ["The measured result is clear."],
            "improvements": [],
            "uncertainties": [],
            "score_awarded": 84.0,
            "human_review_required": False,
            "provider": "Ollama (local)",
            "model": "qwen3:1.7b",
        }

    class FakeEnsemble:
        def __init__(self, *args, **kwargs):
            pass

        def analyze(self, text, calibration=None):
            return {
                "threshold_source": "none",
                "verdict": "Uncalibrated - scores only",
                "warnings": ["No local calibration is available."],
            }

    monkeypatch.setattr(report_grader, "grade_report", fake_grade)
    monkeypatch.setattr(ensemble, "Ensemble", FakeEnsemble)

    result = run_submission_pipeline(store, submission_id)
    assert result["automated_score"] == 84.0
    assert result["auto_release"]["eligible"] is True
    assert result["integrity"]["status"] == "uncalibrated"
    assert result["integrity"]["automatic_penalty"] is False

    _run_automatic_grading(store, submission_id)
    receipt = store.check_receipt(submission_id, token)
    assert receipt["status"] == "released"
    assert receipt["teacher_score"] == 84.0
    assert receipt["feedback_is_automated"] == 1
    assert "Automated feedback generated" in receipt["teacher_feedback"]
    analysis = json.loads(store.get_submission_analysis(submission_id)["result_json"])
    assert analysis["auto_release"]["released"] is True


def test_automatic_release_is_blocked_for_uncertain_grade(tmp_path, monkeypatch):
    import json

    from autolab.detection import ensemble
    from autolab.services import report_grader

    store = PortalStore(tmp_path / "portal")
    assignment_id = store.create_assignment(
        title="Lab report",
        course="Circuits",
        family="DOC",
        instructions="Explain the result.",
        rubric="Use evidence.",
        grading_rubric_json=json.dumps(
            [
                {
                    "criterion": "Evidence",
                    "max_points": 100,
                    "description": "Support claims with measured values.",
                }
            ]
        ),
        automatic_grading=True,
        auto_release=True,
        published=True,
    )
    report = tmp_path / "report.txt"
    report.write_text("Results: 2.5 V.", encoding="utf-8")
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[report],
    )
    monkeypatch.setattr(
        report_grader,
        "grade_report",
        lambda *args, **kwargs: {
            "score_awarded": 60,
            "human_review_required": True,
        },
    )

    class FakeEnsemble:
        def __init__(self, *args, **kwargs):
            pass

        def analyze(self, text, calibration=None):
            return {"threshold_source": "none", "verdict": "Uncalibrated"}

    monkeypatch.setattr(ensemble, "Ensemble", FakeEnsemble)
    result = run_submission_pipeline(store, submission_id)

    assert result["automated_score"] == 60
    assert result["auto_release"]["eligible"] is False
    assert result["auto_release"]["reasons"]
