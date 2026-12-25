"""Lab-report extraction and upload coverage for PDF and DOCX files."""

import json
from io import BytesIO

from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
import pytest

from app.core.config import get_settings
from app.main import app
from app.modules.vision.extract import extract_artifact, read_text_file
from app.providers.local import LocalProvider
from app.providers.mock import MockProvider


def _docx_bytes() -> bytes:
    """Create a small DOCX containing report text and a results table."""
    document = Document()
    document.add_heading("Experiment 2: Lab Report", level=1)
    document.add_paragraph("The measured output voltage was 5 volts.")
    document.add_paragraph("Extended results section. " * 160)
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Input"
    table.cell(0, 1).text = "Output"
    table.cell(1, 0).text = "3 volts"
    table.cell(1, 1).text = "5 volts"
    result = BytesIO()
    document.save(result)
    return result.getvalue()


def _pdf_bytes(text: str) -> bytes:
    """Build a minimal text PDF without relying on external PDF tools."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "
        + str(len(content)).encode("ascii")
        + b" >>\nstream\n"
        + content
        + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode("ascii"))
        pdf.extend(body)
        pdf.extend(b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return bytes(pdf)


def test_extracts_docx_paragraphs_and_tables(tmp_path):
    path = tmp_path / "report.docx"
    path.write_bytes(_docx_bytes())

    text = read_text_file(path)

    assert "The measured output voltage was 5 volts." in text
    assert "Input | Output" in text
    assert "3 volts | 5 volts" in text


def test_extracts_pdf_text_with_page_reference(tmp_path):
    path = tmp_path / "report.pdf"
    path.write_bytes(_pdf_bytes("Measured output voltage: 5 volts."))

    text = read_text_file(path)

    assert "[Page 1]" in text
    assert "Measured output voltage: 5 volts." in text


def test_text_pdf_and_docx_uploads_reach_student_report():
    with TestClient(app) as client:
        login = client.post(
            "/auth/login",
            json={"email": "student@autolab.local", "password": "StudentPass123"},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        labs = client.get("/labs", headers=headers)
        assert labs.status_code == 200
        lab_id = next(item["id"] for item in labs.json() if item["code"] == "CN-101")

        uploaded = client.post(
            "/submissions",
            data={"lab_id": lab_id},
            files=[
                ("files", ("lab_report.pdf", _pdf_bytes("PDF report results are recorded."), "application/pdf")),
                (
                    "files",
                    (
                        "lab_report.docx",
                        _docx_bytes(),
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    ),
                ),
            ],
            headers=headers,
        )
        assert uploaded.status_code == 200, uploaded.text

        report = client.get(
            f"/submissions/{uploaded.json()['id']}/report/student",
            headers=headers,
        )
        assert report.status_code == 200, report.text
        artifacts = {
            item["original_name"]: json.loads(item["representation"])
            for item in report.json()["artifacts"]
        }
        assert "PDF report results are recorded." in artifacts["lab_report.pdf"]["ocr_text"]
        assert "The measured output voltage was 5 volts." in artifacts["lab_report.docx"]["ocr_text"]
        assert "3 volts | 5 volts" in artifacts["lab_report.docx"]["ocr_text"]
        assert len(artifacts["lab_report.docx"]["ocr_text"]) > 2_000
        assert "Extended results section." in artifacts["lab_report.docx"]["ocr_text"]
        assert report.json()["diagnoses"] == []
        assert all(score["needs_review"] for score in report.json()["scores"])


def test_image_only_pdf_is_marked_for_manual_review(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    pdf_buffer = BytesIO()
    writer.write(pdf_buffer)
    path = tmp_path / "scanned_report.pdf"
    path.write_bytes(pdf_buffer.getvalue())

    representation, warnings = extract_artifact(
        path=path,
        filename="lab_report_ok.pdf",
        artifact_id="artifact-test",
        domain="networks",
        family="report",
        provider=MockProvider(),
    )

    assert representation.confidence == 0
    assert any("scanned or image-only reports need manual review" in warning for warning in warnings)


def test_docx_report_uses_local_text_extraction_without_model_call(tmp_path):
    path = tmp_path / "lab_report.docx"
    path.write_bytes(_docx_bytes())

    class ModelMustNotRun:
        name = "local"

        def complete_json(self, task, payload):
            raise AssertionError("Text reports should be extracted without model inference.")

    representation, warnings = extract_artifact(
        path=path,
        filename=path.name,
        artifact_id="artifact-docx",
        domain="control_systems",
        family="report",
        provider=ModelMustNotRun(),
    )

    assert "The measured output voltage was 5 volts." in representation.ocr_text
    assert representation.confidence == 0.85
    assert warnings == []


def test_local_text_artifacts_do_not_require_model_extraction(tmp_path):
    path = tmp_path / "results.csv"
    path.write_bytes(b"time,output\n0.5,2.1\n")

    class ModelMustNotRun:
        name = "local"

        def complete_json(self, task, payload):
            raise AssertionError("Text artifacts should be extracted without model inference.")

    representation, warnings = extract_artifact(
        path=path,
        filename=path.name,
        artifact_id="artifact-csv",
        domain="control_systems",
        family="F5",
        provider=ModelMustNotRun(),
    )

    assert representation.ocr_text == "time,output\n0.5,2.1"
    assert representation.confidence == 0.85
    assert warnings == []


def test_local_provider_sends_images_to_ollama_as_image_data(monkeypatch):
    request_body = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": '{"artifact_id":"artifact-test","confidence":0.8}'}}

    def fake_post(url, json, timeout):
        request_body.update({"url": url, "body": json, "timeout": timeout})
        return Response()

    monkeypatch.setattr("app.providers.local.httpx.post", fake_post)
    result = LocalProvider().complete_json(
        "extract_artifact",
        {"artifact_id": "artifact-test", "text": "diagram", "image_base64": "encoded-image"},
    )

    assert result["artifact_id"] == "artifact-test"
    assert request_body["url"].endswith("/api/chat")
    assert request_body["body"]["model"] == get_settings().local_vlm_model
    assert request_body["body"]["options"]["num_ctx"] == 2048
    assert request_body["body"]["options"]["num_predict"] == 384
    assert request_body["body"]["format"]["properties"]["artifact_id"]["type"] == "string"
    assert request_body["body"]["messages"][1]["images"] == ["encoded-image"]
    assert "image_base64" not in request_body["body"]["messages"][1]["content"]


def test_local_provider_has_a_rubric_grading_prompt(monkeypatch):
    request_body = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"message": {"content": '{"scores":[]}'}}

    def fake_post(url, json, timeout):
        request_body.update({"body": json})
        return Response()

    monkeypatch.setattr("app.providers.local.httpx.post", fake_post)
    LocalProvider().complete_json("grade_submission", {"criteria": []})

    system_prompt = request_body["body"]["messages"][0]["content"]
    assert request_body["body"]["model"] == get_settings().local_grade_model
    assert request_body["body"]["think"] is False
    assert request_body["body"]["format"]["properties"]["scores"]["items"]["additionalProperties"] is False
    assert "Grade the submitted lab evidence" in system_prompt
    assert "provisional proposals" in system_prompt


def test_local_image_result_keeps_the_selected_lab_context(tmp_path):
    path = tmp_path / "plot.png"
    path.write_bytes(b"synthetic image")

    class LocalVisionProvider:
        name = "local"

        def complete_json(self, task, payload):
            return {
                "artifact_id": "model-returned-id",
                "type": "generic",
                "domain": "unknown",
                "confidence": 0.8,
            }

    representation, _ = extract_artifact(
        path=path,
        filename=path.name,
        artifact_id="stored-artifact-id",
        domain="control_systems",
        family="F3",
        provider=LocalVisionProvider(),
    )

    assert representation.artifact_id == "stored-artifact-id"
    assert representation.type == "F3"
    assert representation.domain == "control_systems"


@pytest.mark.parametrize(
    ("filename", "payload", "content_type"),
    [
        ("CSLabManualpng.pdf", _pdf_bytes("Step response settling time and overshoot."), "application/pdf"),
        (
            "control_manual.docx",
            _docx_bytes(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
    ],
)
def test_pdf_and_docx_course_manuals_can_be_indexed(filename, payload, content_type):
    with TestClient(app) as client:
        login = client.post(
            "/auth/login",
            json={"email": "instructor@autolab.local", "password": "InstructorPass1"},
        )
        assert login.status_code == 200, login.text
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        labs = client.get("/labs", headers=headers)
        control_lab = next(item for item in labs.json() if item["code"] == "CS-401")

        indexed = client.post(
            "/knowledge/ingest",
            data={"lab_id": control_lab["id"]},
            files={"file": (filename, payload, content_type)},
            headers=headers,
        )
        assert indexed.status_code == 200, indexed.text
        assert indexed.json()["chunks"] == 1


def test_scanned_course_pdf_reports_ocr_requirement():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    buffer = BytesIO()
    writer.write(buffer)

    with TestClient(app) as client:
        login = client.post(
            "/auth/login",
            json={"email": "instructor@autolab.local", "password": "InstructorPass1"},
        )
        assert login.status_code == 200, login.text
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        labs = client.get("/labs", headers=headers)
        control_lab = next(item for item in labs.json() if item["code"] == "CS-401")

        response = client.post(
            "/knowledge/ingest",
            data={"lab_id": control_lab["id"]},
            files={"file": ("CSLabManualpng.pdf", buffer.getvalue(), "application/pdf")},
            headers=headers,
        )

    assert response.status_code == 400
    assert "run OCR to make it searchable" in response.json()["detail"]
