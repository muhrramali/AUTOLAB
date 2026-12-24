"""Safe, local-first analysis of submitted artifacts."""
from __future__ import annotations

import ast
import csv
import json
import math
import re
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from pypdf.errors import PdfReadError

from autolab.data.portal_store import PortalStore
from autolab.services import local_qwen

MAX_EXTRACTED_CHARS = 50_000
CHUNK_SIZE = 900
CHUNK_OVERLAP = 120


def _read_text(path: Path) -> tuple[str, str | None]:
    suffix = path.suffix.lower()
    try:
        if suffix in {".txt", ".md", ".py", ".c", ".h", ".cpp", ".java", ".ino",
                      ".csv", ".json", ".graphml"}:
            with path.open("r", encoding="utf-8", errors="replace") as stream:
                text = stream.read(MAX_EXTRACTED_CHARS + 1)
            if len(text) > MAX_EXTRACTED_CHARS:
                return text[:MAX_EXTRACTED_CHARS], "Text truncated at 50,000 characters."
            return text, None
        if suffix == ".ipynb":
            notebook = json.loads(path.read_text(encoding="utf-8"))
            parts = []
            for cell in notebook.get("cells", []):
                source = cell.get("source", [])
                if isinstance(source, list):
                    source = "".join(source)
                if cell.get("cell_type") in {"markdown", "code"}:
                    parts.append(str(source))
            text = "\n".join(parts)
            if len(text) > MAX_EXTRACTED_CHARS:
                return text[:MAX_EXTRACTED_CHARS], "Text truncated at 50,000 characters."
            return text, None
        if suffix == ".docx":
            with zipfile.ZipFile(path) as archive:
                document = ElementTree.fromstring(archive.read("word/document.xml"))
            text = " ".join(
                node.text or ""
                for node in document.iter()
                if node.tag.endswith("}t")
            )
            if len(text) > MAX_EXTRACTED_CHARS:
                return text[:MAX_EXTRACTED_CHARS], "Text truncated at 50,000 characters."
            return text, None
        if suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(path), strict=False)
            parts = []
            total = 0
            for page_number, page in enumerate(reader.pages[:50], start=1):
                part = page.extract_text() or ""
                remaining = max(0, MAX_EXTRACTED_CHARS - total)
                parts.append(f"[Page {page_number}]\n{part[:remaining]}")
                total += len(parts[-1])
                if total >= MAX_EXTRACTED_CHARS:
                    break
            text = "\n".join(parts)
            if not text.strip():
                return "", "No embedded PDF text was found; OCR is not configured."
            notes = []
            if len(reader.pages) > 50:
                notes.append("Only the first 50 PDF pages were extracted.")
            if total >= MAX_EXTRACTED_CHARS:
                notes.append("PDF text was truncated at 50,000 characters.")
            return text, "; ".join(notes) or None
        if suffix in {".png", ".jpg", ".jpeg"}:
            return "", "Image OCR/VLM is not configured; instructor inspection required."
        if suffix == ".xlsx":
            return "", "Spreadsheet extraction is not configured for this installation."
    except (
        OSError,
        UnicodeError,
        ValueError,
        KeyError,
        ImportError,
        zipfile.BadZipFile,
        ElementTree.ParseError,
        PdfReadError,
    ) as exc:
        return "", f"Extraction failed ({type(exc).__name__}): {exc}"
    return "", f"No text extractor is configured for {suffix or 'this file'}."


def _chunks(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - CHUNK_OVERLAP
    return chunks


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", text.casefold())


def _retrieve(
    query: str, references: list[dict], top_k: int = 5
) -> tuple[list[dict], list[dict]]:
    documents = []
    skipped = []
    for reference in references:
        text, error = _read_text(Path(reference["path"]))
        if error or not text:
            skipped.append(
                {
                    "source": reference["original_name"],
                    "reason": error or "No text was extracted.",
                }
            )
            continue
        for index, chunk in enumerate(_chunks(text), start=1):
            tokens = _tokens(chunk)
            if tokens:
                documents.append(
                    {
                        "source": reference["original_name"],
                        "chunk": index,
                        "text": chunk,
                        "tokens": tokens,
                    }
                )
    query_tokens = _tokens(query)
    if not documents or not query_tokens:
        return [], skipped

    doc_freq = Counter(
        token for token in set(query_tokens)
        for document in documents
        if token in set(document["tokens"])
    )
    average_length = sum(len(doc["tokens"]) for doc in documents) / len(documents)
    scored = []
    for document in documents:
        frequencies = Counter(document["tokens"])
        length = len(document["tokens"])
        score = 0.0
        for token in query_tokens:
            frequency = frequencies[token]
            if not frequency:
                continue
            inverse_frequency = math.log(
                1 + (len(documents) - doc_freq[token] + 0.5)
                / (doc_freq[token] + 0.5)
            )
            denominator = frequency + 1.2 * (
                1 - 0.75 + 0.75 * length / max(average_length, 1)
            )
            score += inverse_frequency * frequency * 2.2 / denominator
        if score > 0:
            scored.append((score, document))
    scored.sort(key=lambda item: (-item[0], item[1]["source"], item[1]["chunk"]))
    citations = [
        {
            "source": document["source"],
            "chunk": document["chunk"],
            "score": round(score, 4),
            "text": document["text"][:600],
        }
        for score, document in scored[:top_k]
    ]
    return citations, skipped


def _analyze_file(family: str, path: Path, text: str) -> dict:
    if family == "DOC" and text.strip():
        from autolab.grading.report_feedback import analyze_report

        return {
            "type": "structural_report_baseline",
            "result": analyze_report(text),
            "note": "Uses generic structural checks, not the assignment-specific rubric.",
            "advisory": True,
        }
    if family == "CODE" and path.suffix.lower() == ".py" and text.strip():
        try:
            tree = ast.parse(text)
            return {
                "type": "python_static_syntax",
                "syntax_valid": True,
                "top_level_definitions": [
                    node.name for node in tree.body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                ],
                "note": "Student code was parsed but never executed.",
                "advisory": True,
            }
        except SyntaxError as exc:
            return {
                "type": "python_static_syntax",
                "syntax_valid": False,
                "line": exc.lineno,
                "message": exc.msg,
                "note": "Student code was parsed but never executed.",
                "advisory": True,
            }
    if family == "EMB" and path.suffix.lower() == ".ino" and text.strip():
        from autolab.diagnosis.embedded_diagnosis import analyze_ino

        return {
            "type": "embedded_static_checks",
            "findings": analyze_ino(text),
            "advisory": True,
        }
    if family == "EMB" and path.suffix.lower() == ".csv" and text.strip():
        from autolab.diagnosis.embedded_diagnosis import analyze_serial_log

        return {
            "type": "embedded_serial_log",
            "result": analyze_serial_log(text),
            "advisory": True,
        }
    if family == "NET" and path.suffix.lower() in {".graphml", ".csv"}:
        from autolab.diagnosis.network_diagnosis import diagnose_graph, load_topology

        try:
            result = diagnose_graph(load_topology(path))
        except (OSError, ValueError, KeyError) as exc:
            return {"type": "network_topology", "error": str(exc), "advisory": True}
        return {"type": "network_topology", "result": result, "advisory": True}
    if family == "DATA" and path.suffix.lower() == ".csv":
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream)
                headers = next(reader, [])
                row_count = sum(1 for _ in reader)
            return {
                "type": "data_csv_structure",
                "columns": headers[:100],
                "row_count": row_count,
                "note": "No expected-results contract is configured; no score was assigned.",
                "advisory": True,
            }
        except (OSError, csv.Error) as exc:
            return {"type": "data_csv_structure", "error": str(exc), "advisory": True}
    if family == "CIRC":
        from autolab.diagnosis.circuit_diagnosis import guided_checklist

        return {
            "type": "guided_circuit_checklist",
            "checklist": guided_checklist(),
            "note": "Image diagnosis is not configured; this is not a VLM result.",
            "advisory": True,
        }
    return {
        "type": "manual_review",
        "note": "No configured deterministic analyzer for this artifact.",
        "advisory": True,
    }


def _rubric_context(
    assignment: dict, references: list[dict], *, required: bool = True
) -> str:
    sections = []
    rubric = (assignment.get("rubric") or "").strip()
    if rubric:
        sections.append(f"Assignment rubric:\n{rubric}")

    for reference in references:
        path = Path(reference["path"])
        name = reference["original_name"]
        if "rubric" not in name.casefold() and path.suffix.lower() not in {
            ".docx",
        }:
            continue
        text, error = _read_text(path)
        if error:
            raise ValueError(
                f"Could not read attached rubric '{name}': {error}"
            )
        if text.strip():
            sections.append(f"Attached rubric/reference ({name}):\n{text.strip()}")

    if not sections and required:
        raise ValueError(
            "Local Qwen review needs rubric text or an attached readable "
            "rubric file."
        )
    return "\n\n".join(sections)


def _retrieved_reference_context(citations: list[dict]) -> str:
    return "\n\n".join(
        f"[Source: {item['source']}; chunk {item['chunk']}]\n{item['text']}"
        for item in citations
    )


def run_submission_pipeline(
    store: PortalStore,
    submission_id: str,
    *,
    use_local_qwen: bool = False,
    qwen_model: str = local_qwen.DEFAULT_REVIEW_MODEL,
) -> dict:
    submission = store.get_submission(submission_id)
    if submission is None:
        raise ValueError(f"Submission not found: {submission_id}")
    assignment = store.get_assignment(submission["assignment_id"])
    if assignment is None:
        raise ValueError("The assignment for this submission no longer exists.")
    automatic_grading = bool(assignment.get("automatic_grading"))
    if automatic_grading and submission["family"] != "DOC":
        raise ValueError("Automatic rubric grading is currently for DOC reports.")
    if use_local_qwen and submission["family"] != "DOC":
        raise ValueError("Local Qwen rubric review is currently for DOC reports.")

    artifact_results = []
    extracted_text: list[tuple[str, str]] = []
    for artifact in submission["files"]:
        path = Path(artifact["path"])
        ocr_result = None
        if (use_local_qwen or automatic_grading) and path.suffix.lower() == ".pdf":
            ocr_result = local_qwen.extract_pdf_with_rapidocr(path)
            text = ocr_result["text"]
            error = "; ".join(ocr_result["notes"]) or None
        else:
            text, error = _read_text(path)
        if text:
            extracted_text.append((artifact["original_name"], text))
        artifact_result = {
            "name": artifact["original_name"],
            "sha256": artifact["sha256"],
            "extraction_status": (
                "complete" if text and not error
                else "partial" if text
                else "needs_manual_review"
            ),
            "extraction_note": error or "",
            "extracted_characters": len(text),
            "analysis": _analyze_file(submission["family"], path, text),
        }
        if ocr_result is not None:
            artifact_result["ocr"] = {
                "provider": ocr_result["provider"],
                "pages": ocr_result["page_count"],
                "pages_processed": ocr_result["pages_processed"],
                "pages_ocr": ocr_result["ocr_pages"],
                "notes": ocr_result["notes"],
            }
        artifact_results.append(artifact_result)

    references = store.get_assignment_files(submission["assignment_id"])
    query = "\n".join(
        [
            assignment["instructions"],
            assignment["rubric"],
            *[text[:2_000] for _, text in extracted_text],
        ]
    )
    evidence, skipped_references = _retrieve(query, references)
    local_review = {
        "status": "not_requested",
        "provider": None,
        "model": None,
    }
    if use_local_qwen:
        report_text = "\n\n".join(
            f"[Artifact: {name}]\n{text}" for name, text in extracted_text
        )
        rubric = _rubric_context(assignment, references)
        reference_context = _retrieved_reference_context(evidence)
        local_review = (
            {
                "status": "not_run",
                "provider": "Ollama (local)",
                "model": qwen_model,
                "reason": "No readable report text was extracted.",
                "human_review_required": True,
                "score_awarded": None,
            }
            if not report_text.strip()
            else {
                "status": "completed",
                **local_qwen.review_report_with_qwen(
                    report_text,
                    rubric,
                    assignment["instructions"],
                    model=qwen_model,
                    reference_context=reference_context,
                ),
            }
        )
    report_text = "\n\n".join(
        f"[Artifact: {name}]\n{text}" for name, text in extracted_text
    )
    integrity = {
        "status": "not_run",
        "reason": "Automatic grading is not enabled for this assignment.",
        "automatic_penalty": False,
    }
    if automatic_grading:
        try:
            from autolab import config
            from autolab.detection.ensemble import Ensemble

            if not report_text.strip():
                integrity = {
                    "status": "failed",
                    "reason": (
                        "No readable report text was available for "
                        "AI-risk analysis."
                    ),
                    "automatic_penalty": False,
                }
            else:
                detection = Ensemble().analyze(
                    report_text, calibration=config.load_calibration()
                )
                integrity = {
                    "status": (
                        "completed"
                        if detection["threshold_source"] != "none"
                        else "uncalibrated"
                    ),
                    "result": detection,
                    "automatic_penalty": False,
                    "grade_independent": True,
                }
        except (ImportError, OSError, RuntimeError, ValueError) as exc:
            integrity = {
                "status": "failed",
                "reason": (
                    f"AI-risk analysis could not complete "
                    f"({type(exc).__name__}); no integrity conclusion was made."
                ),
                "automatic_penalty": False,
                "grade_independent": True,
            }

    rubric_grading = {
        "status": "not_requested",
        "provider": None,
        "model": None,
    }
    if automatic_grading:
        from autolab.services.local_qwen import LocalAnalysisError
        from autolab.services.report_grader import (
            ReportGradingError,
            grade_report,
        )

        provider = "openai" if assignment.get("openai_opt_in") else "local"
        try:
            rubric_text = (
                assignment.get("rubric") or ""
                if provider == "openai"
                else _rubric_context(assignment, references, required=False)
            )
            rubric_grading = {
                "status": "completed",
                **grade_report(
                    report_text,
                    rubric_text,
                    assignment["instructions"],
                    assignment["grading_rubric_json"],
                    provider=provider,
                    reference_context=_retrieved_reference_context(evidence),
                ),
            }
        except (LocalAnalysisError, ReportGradingError, ValueError) as exc:
            rubric_grading = {
                "status": "failed",
                "provider": "OpenAI API" if provider == "openai" else "Ollama (local)",
                "model": None,
                "reason": str(exc),
                "human_review_required": True,
                "score_awarded": None,
            }

    all_extraction_complete = all(
        item["extraction_status"] == "complete"
        for item in artifact_results
    )
    grade_complete = (
        rubric_grading.get("status") == "completed"
        and not rubric_grading.get("human_review_required", True)
    )
    grade_score = rubric_grading.get("score_awarded")
    auto_release_reasons = []
    if automatic_grading and assignment.get("auto_release"):
        if not all_extraction_complete:
            auto_release_reasons.append(
                "One or more files were only partially extracted."
            )
        if not grade_complete:
            auto_release_reasons.append(
                "The grading response needs instructor review or is incomplete."
            )
        if integrity["status"] == "failed":
            auto_release_reasons.append(
                "Required AI-risk analysis did not complete."
            )
    can_auto_release = (
        automatic_grading
        and bool(assignment.get("auto_release"))
        and grade_score is not None
        and not auto_release_reasons
    )
    needs_manual_review = (
        not all_extraction_complete
        or (automatic_grading and not grade_complete)
        or (automatic_grading and integrity["status"] == "failed")
    )
    result = {
        "pipeline_version": "0.2",
        "status": (
            "needs_manual_review"
            if needs_manual_review
            else "ready_for_teacher_review"
        ),
        "human_review_required": (
            needs_manual_review
            or not automatic_grading
            or not assignment.get("auto_release")
        ),
        "automated_score": grade_score,
        "artifacts": artifact_results,
        "local_qwen_review": local_review,
        "rubric_grading": rubric_grading,
        "auto_release": {
            "enabled": bool(assignment.get("auto_release")),
            "eligible": can_auto_release,
            "released": False,
            "reasons": auto_release_reasons,
        },
        "retrieval": {
            "method": "BM25 lexical retrieval",
            "status": "completed" if evidence else "no_matching_course_evidence",
            "citations": evidence,
            "skipped_references": skipped_references,
        },
        "integrity": integrity,
        "limitations": [
            "No submitted code is executed.",
            "Embedding-based hybrid retrieval is not configured.",
            "AI-writing signals are advisory, may be inaccurate, and never "
            "change the academic grade.",
        ],
    }
    if use_local_qwen:
        result["limitations"].append(
            "Local OCR and Qwen rubric suggestions may be inaccurate; verify "
            "all evidence against the original pages. No advisory score is awarded."
        )
    if automatic_grading:
        result["limitations"].append(
            "The numeric grade is the application-calculated sum of "
            "teacher-weighted criterion points; verify rubric alignment and "
            "evidence before release."
        )
        if assignment.get("openai_opt_in"):
            result["limitations"].append(
                "OpenAI API is enabled for this assignment; extracted report "
                "text, rubric/instructions, and matching teacher-reference "
                "excerpts may be sent to OpenAI."
            )
    store.save_submission_analysis(
        submission_id, result["status"], json.dumps(result, ensure_ascii=False)
    )
    return result
