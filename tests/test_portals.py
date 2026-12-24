from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from autolab.data.portal_store import PortalStore
from autolab.gui.portals import (
    SESSION_COOKIE,
    _analysis_markdown,
    _check_student_receipt,
    _submit_student,
    build_student_portal,
    build_teacher_portal,
)
from autolab.gui.web import _home_page, create_web_app


def _assignment(store: PortalStore, *, published: bool = True) -> str:
    return store.create_assignment(
        title="Lab 1",
        course="CSE Lab",
        family="DOC",
        instructions="Submit your report.",
        rubric="Correctness and evidence.",
        published=published,
    )


def test_student_submission_requires_published_assignment(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store, published=False)
    artifact = tmp_path / "report.txt"
    artifact.write_text("student work", encoding="utf-8")

    with pytest.raises(ValueError, match="not currently accepting"):
        store.submit(
            assignment_id=assignment_id,
            student_id="student-1",
            uploads=[artifact],
        )


def test_teacher_reference_files_are_stored_separately(tmp_path):
    store = PortalStore(tmp_path / "portal")
    reference = tmp_path / "hidden-tests.py"
    reference.write_text("assert True", encoding="utf-8")
    assignment_id = store.create_assignment(
        title="Code lab",
        course="CSE Lab",
        family="CODE",
        instructions="Submit your solution.",
        rubric="Correctness.",
        published=True,
        reference_uploads=[reference],
    )

    assignment = store.get_assignment(assignment_id)
    private_files = store.get_assignment_files(assignment_id)
    assert "reference_files" not in assignment
    assert len(private_files) == 1
    assert Path(private_files[0]["path"]).read_text(encoding="utf-8") == "assert True"


def test_receipt_hides_review_until_teacher_releases_it(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store)
    artifact = tmp_path / "report.txt"
    artifact.write_text("student work", encoding="utf-8")

    submission_id, token = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[artifact],
    )
    assert store.check_receipt(submission_id, "wrong-token") is None
    assert store.check_receipt(submission_id, token)["teacher_score"] is None

    store.review_submission(
        submission_id,
        score=82,
        feedback="Add more evidence.",
        integrity_notes="Private note",
        release=False,
    )
    private_receipt = store.check_receipt(submission_id, token)
    assert private_receipt["status"] == "reviewed"
    assert private_receipt["teacher_feedback"] == ""

    store.review_submission(
        submission_id,
        score=82,
        feedback="Add more evidence.",
        integrity_notes="Private note",
        release=True,
    )
    released = store.check_receipt(submission_id, token)
    assert released["status"] == "released"
    assert released["teacher_score"] == 82
    assert released["teacher_feedback"] == "Add more evidence."
    assert "integrity_notes" not in released


def test_student_upload_family_validation_and_private_storage(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store)
    wrong_file = tmp_path / "solution.py"
    wrong_file.write_text("print('not a report')", encoding="utf-8")

    with pytest.raises(ValueError, match="not valid for DOC"):
        store.submit(
            assignment_id=assignment_id,
            student_id="student-1",
            uploads=[wrong_file],
        )

    report = tmp_path / ".." / "report.txt"
    report.write_text("private work", encoding="utf-8")
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[report],
    )
    saved = store.get_submission(submission_id)["files"][0]
    saved_path = Path(saved["path"]).resolve()
    assert saved_path.is_relative_to(store.root.resolve())
    assert saved_path.name != report.name
    assert saved_path.read_text(encoding="utf-8") == "private work"


@pytest.mark.parametrize(
    ("family", "extension"),
    [
        ("CODE", ".py"),
        ("EMB", ".ino"),
        ("DATA", ".csv"),
        ("DOC", ".pdf"),
        ("DOC", ".docx"),
        ("DOC", ".txt"),
        ("DOC", ".md"),
        ("CIRC", ".png"),
        ("NET", ".graphml"),
    ],
)
def test_student_portal_accepts_each_artifact_family(
    tmp_path, family, extension
):
    store = PortalStore(tmp_path / "portal")
    assignment_id = store.create_assignment(
        title=f"{family} task",
        course="CSE Lab",
        family=family,
        instructions="Upload the requested artifact.",
        rubric="Instructor review.",
        published=True,
    )
    artifact = tmp_path / f"submission{extension}"
    artifact.write_bytes(b"sample artifact")

    submission_id, token = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[artifact],
    )

    assert store.check_receipt(submission_id, token)["status"] == "submitted"
    assert store.get_submission(submission_id)["family"] == family


def test_feedback_cannot_be_released_without_instructor_comment(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store)
    artifact = tmp_path / "report.txt"
    artifact.write_text("student work", encoding="utf-8")
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[artifact],
    )

    with pytest.raises(ValueError, match="Add instructor feedback"):
        store.review_submission(
            submission_id,
            score=82,
            feedback="",
            release=True,
        )


def test_automatic_review_does_not_overwrite_instructor_review(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store)
    artifact = tmp_path / "report.txt"
    artifact.write_text("student work", encoding="utf-8")
    submission_id, _ = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[artifact],
    )
    store.review_submission(
        submission_id,
        score=91,
        feedback="Instructor feedback.",
        release=False,
    )

    with pytest.raises(ValueError, match="did not overwrite"):
        store.save_automated_review(
            submission_id,
            score=40,
            feedback="Generated feedback.",
            release=True,
        )

    submission = store.get_submission(submission_id)
    assert submission["teacher_score"] == 91
    assert submission["teacher_feedback"] == "Instructor feedback."


def test_existing_portal_database_gets_safe_grading_defaults(tmp_path):
    import sqlite3

    root = tmp_path / "portal"
    root.mkdir()
    database = root / "portal.sqlite3"
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE assignments (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            course TEXT NOT NULL,
            family TEXT NOT NULL,
            instructions TEXT NOT NULL,
            rubric TEXT NOT NULL,
            due_at TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE submissions (
            id TEXT PRIMARY KEY,
            assignment_id TEXT NOT NULL,
            student_id TEXT NOT NULL,
            receipt_hash TEXT NOT NULL,
            status TEXT NOT NULL,
            teacher_score REAL,
            teacher_feedback TEXT NOT NULL DEFAULT '',
            submitted_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        INSERT INTO assignments VALUES
            ('old-assignment', 'Old lab', 'Circuits', 'DOC', 'Submit work',
             'Manual rubric', NULL, 'published', '2025-01-01T00:00:00+00:00');
        INSERT INTO submissions VALUES
            ('old-submission', 'old-assignment', 'student-1', 'hash',
             'submitted', NULL, '', '2025-01-01T00:00:00+00:00',
             '2025-01-01T00:00:00+00:00');
        """
    )
    connection.commit()
    connection.close()

    store = PortalStore(root)

    assignment = store.get_assignment("old-assignment")
    submission = store.get_submission("old-submission")
    assert assignment["automatic_grading"] == 0
    assert assignment["auto_release"] == 0
    assert assignment["openai_opt_in"] == 0
    assert assignment["grading_rubric_json"] == "[]"
    assert submission["feedback_is_automated"] == 0


def test_existing_assignment_info_discloses_openai_transfer(tmp_path):
    import json

    store = PortalStore(tmp_path / "portal")
    assignment_id = store.create_assignment(
        title="Cloud-graded report",
        course="Circuits",
        family="DOC",
        instructions="Submit a report.",
        rubric="Use these points.",
        grading_rubric_json=json.dumps(
            [
                {
                    "criterion": "Results",
                    "max_points": 100,
                    "description": "Use measured results.",
                }
            ]
        ),
        automatic_grading=True,
        openai_opt_in=True,
        published=True,
    )

    from autolab.gui.portals import _assignment_info

    info = _assignment_info(store, assignment_id)
    assert "OpenAI API is selected" in info
    assert "sent to OpenAI" in info
    assert "instructor review is required" in info


def test_home_page_shows_one_landing_page_with_two_login_links():
    page = _home_page()
    content = page.body.decode("utf-8")

    assert content.count('<a class="button') == 2
    assert 'href="/login/student">Student sign in</a>' in content
    assert 'href="/login/teacher">Teacher sign in</a>' in content
    assert "<article" not in content
    assert "Open student portal" not in content
    assert "Research tools" not in content


def test_teacher_analysis_displays_retrieved_references_and_no_model_score():
    markdown = _analysis_markdown(
        {
            "status": "ready_for_teacher_review",
            "local_qwen_review": {
                "status": "completed",
                "provider": "Ollama (local)",
                "model": "qwen3:1.7b",
                "summary": "Advisory report review.",
                "criteria": [{
                    "criterion": "Results",
                    "suggested_level": 3,
                    "evidence": "[Page 1] output voltage is 2 V",
                    "rationale": "A measurement is reported.",
                }],
                "strengths": [],
                "improvements": [],
                "uncertainties": [],
            },
            "retrieval": {
                "citations": [{
                    "source": "lab-manual.docx",
                    "chunk": 2,
                    "text": "The expected output voltage is lower than input.",
                }]
            },
            "artifacts": [],
        }
    )

    assert "Retrieved teacher references (BM25)" in markdown
    assert "lab-manual.docx" in markdown
    assert "expected output voltage is lower than input" in markdown
    assert "Not awarded" in markdown


def test_student_receipt_labels_automated_feedback_and_contact_route(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store)
    report = tmp_path / "report.txt"
    report.write_text("Results: 2.5 V.", encoding="utf-8")
    submission_id, token = store.submit(
        assignment_id=assignment_id,
        student_id="student-1",
        uploads=[report],
    )
    store.save_automated_review(
        submission_id,
        score=84,
        feedback="Automated feedback generated from the weighted rubric.",
        release=True,
    )

    view = _check_student_receipt(store, submission_id, token)
    assert "**Automated score:** 84/100" in view
    assert "Automated feedback" in view
    assert "contact your instructor" in view


def test_analysis_view_separates_grade_from_uncalibrated_ai_risk():
    markdown = _analysis_markdown(
        {
            "status": "ready_for_teacher_review",
            "automated_score": 84,
            "rubric_grading": {
                "status": "completed",
                "provider": "Ollama (local)",
                "model": "qwen3:1.7b",
                "summary": "A measured value is reported.",
                "criteria": [
                    {
                        "criterion": "Results",
                        "awarded_points": 84,
                        "max_points": 100,
                        "evidence": "2.5 V",
                        "rationale": "A measured result is provided.",
                        "needs_review": False,
                    }
                ],
            },
            "auto_release": {"released": False, "reasons": []},
            "integrity": {
                "status": "uncalibrated",
                "result": {
                    "verdict": "Uncalibrated - scores only",
                    "scores": {"fast_detect_gpt": 0.2},
                    "warnings": ["No local calibration is available."],
                },
            },
            "local_qwen_review": {"status": "not_requested"},
            "retrieval": {"citations": []},
            "artifacts": [],
        }
    )

    assert "Automated rubric grade" in markdown
    assert "84/100" in markdown
    assert "AI-writing risk (separate from grade)" in markdown
    assert "not percentages" in markdown
    assert "literal percentage" in markdown


def test_portal_interfaces_build_and_teacher_paths_are_mounted(tmp_path):
    store = PortalStore(tmp_path / "portal")
    student_portal = build_student_portal(store)
    teacher_portal = build_teacher_portal(store)
    assert student_portal.blocks
    assert teacher_portal.blocks

    app = create_web_app("test-password", store)
    paths = {route.path for route in app.routes}
    assert "/" in paths
    assert any(path.startswith("/student") for path in paths)
    assert any(path.startswith("/teacher") for path in paths)
    assert any(path.startswith("/research") for path in paths)
    client = TestClient(app, follow_redirects=False)
    assert client.get("/student/").status_code == 303
    assert client.get("/teacher/").status_code == 303
    assert client.get("/research/").status_code == 303
    assert client.get("/login/student").status_code == 200
    assert client.get("/login/teacher").status_code == 200

    failed = client.post(
        "/login/teacher",
        data={"username": "teacher", "password": "wrong-password"},
    )
    assert failed.status_code == 401
    login = client.post(
        "/login/teacher",
        data={"username": "teacher", "password": "test-password"},
    )
    assert login.status_code == 303
    assert client.get("/teacher/").status_code == 200
    assert client.get("/research/").status_code == 200
    assert client.get("/student/").status_code == 403


def test_teacher_password_is_required():
    with pytest.raises(ValueError, match="password is required"):
        create_web_app("")


def test_roster_activation_hashes_password_and_code_is_one_time(tmp_path):
    store = PortalStore(tmp_path / "portal")
    accounts = store.add_roster_students(
        [{"student_id": "S-001", "name": "Student One", "email": "s1@example.edu"}]
    )
    code = accounts[0]["activation_code"]
    assert store.authenticate_student("S-001", "a long secret passphrase") is None

    store.activate_student_account("S-001", code, "a long secret passphrase")
    assert store.authenticate_student("S-001", "wrong password") is None
    assert store.authenticate_student("S-001", "a long secret passphrase") == {
        "student_id": "S-001",
        "full_name": "Student One",
    }
    with pytest.raises(ValueError, match="invalid, expired, or already used"):
        store.activate_student_account("S-001", code, "another long passphrase")


def test_student_route_uses_authenticated_roster_identity(tmp_path):
    store = PortalStore(tmp_path / "portal")
    student = store.add_roster_students(
        [{"student_id": "S-002", "name": "Student Two", "email": ""}]
    )[0]
    store.activate_student_account(
        "S-002", student["activation_code"], "a long secret passphrase"
    )
    client = TestClient(
        create_web_app("teacher-password", store, secure_cookies=False),
        follow_redirects=False,
    )
    login = client.post(
        "/login/student",
        data={"student_id": "S-002", "password": "a long secret passphrase"},
    )
    assert login.status_code == 303
    assert client.get("/student/").status_code == 200
    assert client.get("/teacher/").status_code == 403


def test_session_cookie_is_http_only_and_can_be_marked_secure(tmp_path):
    client = TestClient(
        create_web_app(
            "teacher-password",
            PortalStore(tmp_path / "portal"),
            secure_cookies=True,
        ),
        follow_redirects=False,
    )
    response = client.post(
        "/login/teacher",
        data={"username": "teacher", "password": "teacher-password"},
    )
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" in cookie


def test_roster_csv_requires_headers_and_rejects_duplicate_ids(tmp_path):
    store = PortalStore(tmp_path / "portal")
    malformed = tmp_path / "bad.csv"
    malformed.write_text("id,name\nS-1,Student\n", encoding="utf-8")
    with pytest.raises(ValueError, match="student_id,name,email"):
        store.import_student_roster(malformed)

    with pytest.raises(ValueError, match="Duplicate student_id"):
        store.add_roster_students(
            [
                {"student_id": "S-1", "name": "Student One", "email": ""},
                {"student_id": "s-1", "name": "Student Two", "email": ""},
            ]
        )


def test_roster_csv_import_issues_individual_activation_codes(tmp_path):
    store = PortalStore(tmp_path / "portal")
    roster = tmp_path / "roster.csv"
    roster.write_text(
        "student_id,name,email\nS-3,Student Three,s3@example.edu\n",
        encoding="utf-8",
    )

    created = store.import_student_roster(roster)

    assert created[0]["student_id"] == "S-3"
    assert created[0]["name"] == "Student Three"
    assert created[0]["activation_code"]


def test_submission_uses_the_authenticated_student_id(tmp_path):
    store = PortalStore(tmp_path / "portal")
    assignment_id = _assignment(store)
    artifact = tmp_path / "report.txt"
    artifact.write_text("student work", encoding="utf-8")
    token = store.create_auth_session("student", "S-100")
    request = SimpleNamespace(cookies={SESSION_COOKIE: token})

    message = _submit_student(store, assignment_id, [artifact], request)

    assert "Submission received" in message
    assert store.list_submissions()[0]["student_id"] == "S-100"
