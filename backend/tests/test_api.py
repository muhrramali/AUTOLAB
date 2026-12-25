"""Acceptance checks for auth, uploads, reports, and mock grading."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.db.models import AuditLog
from app.db.session import SessionLocal
from app.main import app
from app.providers.mock import MockProvider

SAME_TEXT = (
    "The student configures the gateway on each personal computer and checks "
    "the subnet mask before saving the packet tracer file for the networks lab session today."
)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient, email: str, password: str) -> str:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _lab_id(client: TestClient, token: str, code: str = "CN-101") -> str:
    response = client.get("/labs", headers=_auth(token))
    assert response.status_code == 200
    for lab in response.json():
        if lab["code"] == code:
            return lab["id"]
    raise AssertionError(code)


def _register(client: TestClient) -> str:
    email = f"student-{uuid4().hex[:8]}@autolab.local"
    response = client.post(
        "/auth/register",
        json={"email": email, "full_name": "Test Student", "password": "StudentPass123", "role": "instructor"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["role"] == "student"
    return body["access_token"]


def _upload(client: TestClient, token: str, lab_id: str, name: str, content: bytes):
    return client.post(
        "/submissions",
        data={"lab_id": lab_id},
        files=[("files", (name, content, "text/plain"))],
        headers=_auth(token),
    )


def test_health(client: TestClient):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["demo_mode"] is True


def test_student_cannot_open_instructor_report(client: TestClient):
    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    student = _register(client)
    lab_id = _lab_id(client, student)
    uploaded = _upload(client, student, lab_id, "address_ok.txt", b"Gateway is set.\n")
    assert uploaded.status_code == 200, uploaded.text
    submission_id = uploaded.json()["id"]
    denied = client.get(f"/submissions/{submission_id}/report/instructor", headers=_auth(student))
    assert denied.status_code == 403
    allowed = client.get(f"/submissions/{submission_id}/report/instructor", headers=_auth(instructor))
    assert allowed.status_code == 200


def test_student_cannot_open_another_submission(client: TestClient):
    first = _register(client)
    second = _register(client)
    lab_id = _lab_id(client, first)
    uploaded = _upload(client, first, lab_id, "address_ok.txt", b"Gateway is set.\n")
    submission_id = uploaded.json()["id"]
    denied = client.get(f"/submissions/{submission_id}", headers=_auth(second))
    assert denied.status_code == 403


def test_bad_and_large_files_are_rejected(client: TestClient):
    student = _register(client)
    lab_id = _lab_id(client, student)
    bad = _upload(client, student, lab_id, "notes.exe", b"nope")
    assert bad.status_code == 400
    assert "does not accept" in bad.json()["detail"]
    huge = _upload(client, student, lab_id, "big_ok.txt", b"x" * (10 * 1024 * 1024 + 1))
    assert huge.status_code == 400
    assert "larger than" in huge.json()["detail"]


def test_clean_fault_and_low_confidence(client: TestClient):
    student = _register(client)
    lab_id = _lab_id(client, student)
    clean = _upload(client, student, lab_id, "address_ok.txt", b"The gateway matches the figure.\n")
    assert clean.status_code == 200
    report = client.get(f"/submissions/{clean.json()['id']}/report/student", headers=_auth(student))
    body = report.json()
    assert body["demo_label"] == "DEMO DATA"
    assert body["diagnoses"] == []
    assert body["grade_status"] == "awaiting_instructor"
    assert body["scores"] == []
    assert body["feedback"]["solution"] == ""
    assert "DEMO DATA" in body["feedback"]["hint"]

    unsure = _upload(client, student, lab_id, "reading_unsure_ok.txt", b"Maybe the gateway is set.\n")
    unsure_report = client.get(
        f"/submissions/{unsure.json()['id']}/report/student",
        headers=_auth(student),
    ).json()
    assert all(item["needs_review"] is True for item in unsure_report["scores"])

    fault = _upload(client, student, lab_id, "address_fault.txt", b"The gateway was left blank.\n")
    fault_report = client.get(
        f"/submissions/{fault.json()['id']}/report/student",
        headers=_auth(student),
    ).json()
    assert fault_report["diagnoses"]
    assert fault_report["diagnoses"][0]["evidence"]
    assert "integrity_flags" not in fault_report


def test_release_and_copy_flag(client: TestClient):
    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    first = _register(client)
    second = _register(client)
    lab_id = _lab_id(client, first)
    uploaded = _upload(client, first, lab_id, "shared_a.txt", SAME_TEXT.encode())
    submission_id = uploaded.json()["id"]
    hidden = client.get(f"/submissions/{submission_id}/report/student", headers=_auth(first)).json()
    assert hidden["feedback"]["solution"] == ""
    released = client.post(
        f"/submissions/{submission_id}/review",
        json={"approved": True, "released_level": "solution", "comment": "Checked."},
        headers=_auth(instructor),
    )
    assert released.status_code == 200, released.text
    shown = client.get(f"/submissions/{submission_id}/report/student", headers=_auth(first)).json()
    assert shown["feedback"]["solution"]
    assert "plagiarism" not in released.text.lower()
    assert "cheating" not in released.text.lower()

    copy = _upload(client, second, lab_id, "shared_b.txt", SAME_TEXT.encode())
    instructor_view = client.get(
        f"/submissions/{copy.json()['id']}/report/instructor",
        headers=_auth(instructor),
    ).json()
    assert any(item["kind"] == "copied" for item in instructor_view["integrity_flags"])


def test_student_grade_is_hidden_until_approval_and_reanalysis_revokes_release(client: TestClient):
    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    student = _register(client)
    lab_id = _lab_id(client, student)
    uploaded = _upload(client, student, lab_id, "address_ok.txt", b"The gateway matches the lab notes.")
    submission_id = uploaded.json()["id"]

    pending = client.get(
        f"/submissions/{submission_id}/report/student",
        headers=_auth(student),
    ).json()
    assert pending["grade_status"] == "awaiting_instructor"
    assert pending["scores"] == []
    assert pending["feedback"]["hint"]

    approved = client.post(
        f"/submissions/{submission_id}/review",
        json={"approved": True, "released_level": "solution"},
        headers=_auth(instructor),
    )
    assert approved.status_code == 200, approved.text
    released = client.get(
        f"/submissions/{submission_id}/report/student",
        headers=_auth(student),
    ).json()
    assert released["grade_status"] == "released"
    assert released["scores"]
    assert all(item["needs_review"] is False for item in released["scores"])
    assert released["feedback"]["solution"]

    analyzed = client.post(
        f"/submissions/{submission_id}/analyze",
        json={},
        headers=_auth(instructor),
    )
    assert analyzed.status_code == 200, analyzed.text
    pending_again = client.get(
        f"/submissions/{submission_id}/report/student",
        headers=_auth(student),
    ).json()
    assert pending_again["grade_status"] == "awaiting_instructor"
    assert pending_again["scores"] == []
    assert pending_again["feedback"]["released_level"] == "hint"
    assert pending_again["feedback"]["solution"] == ""


def test_instructor_feedback_edits_are_released_only_with_approval(client: TestClient):
    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    student = _register(client)
    lab_id = _lab_id(client, student)
    uploaded = _upload(client, student, lab_id, "address_ok.txt", b"The gateway matches the lab notes.")
    submission_id = uploaded.json()["id"]
    draft = {
        "hint": "Review the gateway field.",
        "explanation": "The report lists the configured gateway.",
        "solution": "Compare it with the assigned topology.",
    }

    rejected = client.post(
        f"/submissions/{submission_id}/review",
        json={"approved": False, "feedback": draft},
        headers=_auth(instructor),
    )
    assert rejected.status_code == 400

    approved = client.post(
        f"/submissions/{submission_id}/review",
        json={"approved": True, "feedback": draft},
        headers=_auth(instructor),
    )
    assert approved.status_code == 200, approved.text
    student_report = client.get(
        f"/submissions/{submission_id}/report/student",
        headers=_auth(student),
    ).json()
    assert student_report["feedback"]["hint"] == draft["hint"]


def test_control_systems_lab_is_seeded_in_measurements_family(client: TestClient):
    student = _register(client)
    response = client.get("/labs", headers=_auth(student))
    assert response.status_code == 200
    control_lab = next(item for item in response.json() if item["code"] == "CS-401")
    assert control_lab["artifact_family"] == "F3"
    assert control_lab["verification_tier"] == "vision_and_numeric"
    assert len(control_lab["criteria"]) == 4


def test_instructor_can_reanalyze_artifact_or_submission_without_losing_manual_marks(client: TestClient):
    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    student = _register(client)
    lab_id = _lab_id(client, student)
    uploaded = _upload(client, student, lab_id, "address_ok.txt", b"The gateway matches the lab notes.")
    submission_id = uploaded.json()["id"]
    initial = client.get(
        f"/submissions/{submission_id}/report/instructor",
        headers=_auth(instructor),
    ).json()
    artifact_id = initial["artifacts"][0]["id"]
    score = initial["scores"][0]

    denied = client.post(
        f"/submissions/{submission_id}/analyze",
        json={"artifact_id": artifact_id},
        headers=_auth(student),
    )
    assert denied.status_code == 403

    reviewed = client.post(
        f"/submissions/{submission_id}/review",
        json={"scores": [{"criterion_id": score["criterion_id"], "marks": 1}]},
        headers=_auth(instructor),
    )
    assert reviewed.status_code == 200, reviewed.text

    for request_body in ({"artifact_id": artifact_id}, {}):
        analyzed = client.post(
            f"/submissions/{submission_id}/analyze",
            json=request_body,
            headers=_auth(instructor),
        )
        assert analyzed.status_code == 200, analyzed.text
        report = client.get(
            f"/submissions/{submission_id}/report/instructor",
            headers=_auth(instructor),
        ).json()
        saved_score = next(item for item in report["scores"] if item["criterion_id"] == score["criterion_id"])
        assert saved_score["marks"] == 1

    invalid_artifact = client.post(
        f"/submissions/{submission_id}/analyze",
        json={"artifact_id": "not-in-this-submission"},
        headers=_auth(instructor),
    )
    assert invalid_artifact.status_code == 404


def test_knowledge_upload_rejects_file_over_configured_limit(client: TestClient, monkeypatch):
    from types import SimpleNamespace

    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    student = _register(client)
    lab_id = _lab_id(client, student)
    monkeypatch.setattr(
        "app.api.knowledge.get_settings",
        lambda: SimpleNamespace(max_knowledge_upload_mb=1),
    )

    response = client.post(
        "/knowledge/ingest",
        data={"lab_id": lab_id},
        files={"file": ("large-notes.txt", b"x" * (1024 * 1024 + 1), "text/plain")},
        headers=_auth(instructor),
    )
    assert response.status_code == 413
    assert "larger than 1 MB" in response.json()["detail"]


def test_local_provider_generates_rubric_proposals_during_submission_pipeline(client: TestClient, monkeypatch):
    class LocalProviderStub:
        name = "local"
        tasks = []

        def complete_json(self, task, payload):
            self.tasks.append(task)
            if task == "extract_artifact":
                return {
                    "artifact_id": payload["artifact_id"],
                    "type": payload["family"],
                    "domain": payload["domain"],
                    "confidence": 0.9,
                    "ocr_text": payload["text"],
                }
            if task == "grade_submission":
                return {
                    "scores": [
                        {
                            "criterion_id": criterion["criterion_id"],
                            "marks": criterion["max_marks"] - 1,
                            "reason": "Supported by address_ok.txt evidence.",
                            "confidence": 0.8,
                        }
                        for criterion in payload["criteria"]
                    ]
                }
            if task == "draft_feedback":
                return {
                    "hint": "Check the evidence in address_ok.txt.",
                    "explanation": "The report documents the submitted gateway.",
                    "solution": "Compare the value with the lab manual.",
                }
            raise AssertionError(task)

    provider = LocalProviderStub()
    monkeypatch.setattr("app.providers.factory.get_provider", lambda: provider)
    monkeypatch.setattr("app.modules.vision.extract.get_provider", lambda: provider)
    student = _register(client)
    lab_id = _lab_id(client, student)
    uploaded = _upload(client, student, lab_id, "address_ok.txt", b"The gateway matches the lab notes.")
    assert uploaded.status_code == 200, uploaded.text

    student_report = client.get(
        f"/submissions/{uploaded.json()['id']}/report/student",
        headers=_auth(student),
    ).json()
    instructor = _login(client, "instructor@autolab.local", "InstructorPass1")
    report = client.get(
        f"/submissions/{uploaded.json()['id']}/report/instructor",
        headers=_auth(instructor),
    ).json()

    assert "grade_submission" in provider.tasks
    assert "draft_feedback" in provider.tasks
    assert student_report["scores"] == []
    assert student_report["grade_status"] == "awaiting_instructor"
    assert report["scores"]
    assert all(item["needs_review"] is True for item in report["scores"])
    assert all("address_ok.txt" in item["reason"] for item in report["scores"])
    assert report["feedback"]["hint"] == "Check the evidence in address_ok.txt."


def test_pipeline_does_not_hold_sqlite_write_lock_during_artifact_analysis(client: TestClient, monkeypatch):
    class ConcurrentWriteProvider:
        name = "mock"

        def complete_json(self, task, payload):
            with SessionLocal() as other_session:
                other_session.add(
                    AuditLog(
                        id=str(uuid4()),
                        actor_id="lock-test",
                        action="concurrent_write",
                        detail="Committed while artifact analysis is running.",
                    )
                )
                other_session.commit()
            return MockProvider().complete_json(task, payload)

    provider = ConcurrentWriteProvider()
    monkeypatch.setattr("app.providers.factory.get_provider", lambda: provider)
    monkeypatch.setattr("app.modules.vision.extract.get_provider", lambda: provider)

    student = _register(client)
    lab_id = _lab_id(client, student)
    uploaded = _upload(client, student, lab_id, "address_ok.txt", b"The gateway matches the lab notes.")

    assert uploaded.status_code == 200, uploaded.text
    assert uploaded.json()["status"] == "done"
