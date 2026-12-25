"""Run vision, retrieval, reasoning, grading, feedback, and integrity.

One failed step is recorded. The other steps still save their results.
Student code is read as text and is never executed.
"""

import json
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.db.models import (
    Artifact,
    Criterion,
    DiagnosisRow,
    EvidenceRow,
    IntegrityFlagRow,
    KnowledgeChunk,
    Lab,
    Rubric,
    ScoreRow,
    Submission,
)
from app.modules.assessment.grade import grade_with_local_model, propose_scores
from app.modules.feedback.release import draft_feedback_with_local_model, make_feedback
from app.modules.integrity.screen import image_fingerprint, imagehash_available, screen_artifacts
from app.modules.reasoning.engine import build_diagnoses, verify
from app.modules.retrieval.search import hybrid_search
from app.modules.vision.extract import extract_artifact
from app.modules.vision.families import IMAGE_SUFFIXES
from app.schemas.contracts import ArtifactRepresentation, Evidence


def _loads(raw: str) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    return value if isinstance(value, list) else []


def execute_pipeline(db: Session, submission_id: str, artifact_ids: set[str] | None = None) -> None:
    """Refresh machine results for one submission. Instructor reviews are kept."""
    submission = db.get(Submission, submission_id)
    if submission is None:
        return
    lab = db.get(Lab, submission.lab_id)
    if lab is None:
        submission.status = "failed"
        submission.failed_modules = json.dumps(["pipeline: lab missing"])
        return

    submission.status = "running"
    db.commit()
    failed: list[str] = []
    saved_scores = db.query(ScoreRow).filter(ScoreRow.submission_id == submission_id).all()
    instructor_scores = {
        item.criterion_id: (item.marks, item.reason, item.confidence, item.needs_review)
        for item in saved_scores
        if item.reason.startswith("Instructor set this mark.")
    }

    artifacts = db.query(Artifact).filter(Artifact.submission_id == submission_id).all()
    representations: list[ArtifactRepresentation] = []
    submission_evidence: list[Evidence] = []
    provider_name = ""
    provider = None
    try:
        from app.providers.factory import get_provider

        provider = get_provider()
        provider_name = provider.name
    except Exception as exc:
        failed.append(f"provider: {exc}")

    demo = provider_name == "mock"
    submission.demo_label = "DEMO DATA" if demo else ""

    for artifact in artifacts:
        if artifact_ids is not None and artifact.id not in artifact_ids:
            if artifact.representation_json and artifact.representation_json != "{}":
                try:
                    representations.append(
                        ArtifactRepresentation.model_validate_json(artifact.representation_json)
                    )
                except Exception as exc:
                    failed.append(f"vision:{artifact.original_name}: saved representation is invalid: {exc}")
            continue
        try:
            representation, warnings = extract_artifact(
                path=Path(artifact.stored_path),
                filename=artifact.original_name,
                artifact_id=artifact.id,
                domain=lab.domain,
                family=lab.artifact_family,
                provider=provider,
            )
            failed.extend(warnings)
            artifact.representation_json = representation.model_dump_json()
            artifact.text_content = representation.ocr_text or ""
            representations.append(representation)
            for message in representation.error_messages:
                submission_evidence.append(
                    Evidence(
                        id=str(uuid4()),
                        kind="submission",
                        source=artifact.original_name,
                        page_or_region=artifact.original_name,
                        excerpt=message,
                    )
                )
        except Exception as exc:
            failed.append(f"vision:{artifact.original_name}: {exc}")

    knowledge: list[Evidence] = []
    try:
        rows = db.query(KnowledgeChunk).filter(KnowledgeChunk.lab_id == lab.id).all()
        chunks = [
            {"id": row.id, "source": row.source, "page": row.page, "text": f"{row.heading}\n{row.text}"}
            for row in rows
        ]
        query_parts = [lab.expected_solution]
        for item in representations:
            query_parts.extend(item.error_messages)
            query_parts.append(item.ocr_text[:1000])
        knowledge = [
            hit.model_copy(update={"id": str(uuid4())})
            for hit in hybrid_search("\n".join(query_parts), chunks, top_k=5)
        ]
    except Exception as exc:
        failed.append(f"retrieval: {exc}")

    evidence_by_id: dict[str, Evidence] = {}
    for item in submission_evidence + knowledge:
        evidence_by_id[item.id] = item
        db.add(
            EvidenceRow(
                id=item.id,
                submission_id=submission_id,
                kind=item.kind,
                source=item.source,
                page_or_region=item.page_or_region,
                excerpt=item.excerpt,
            )
        )

    diagnoses = []
    try:
        drafted = []
        for representation in representations:
            drafted.extend(
                build_diagnoses(representation, lab.expected_solution, knowledge, submission_evidence)
            )
        diagnoses, notes = verify(drafted, evidence_by_id)
        failed.extend(notes)
        for item in diagnoses:
            if not item.evidence_ids:
                failed.append("reasoning: refused to save a diagnosis without evidence")
                continue
            db.add(
                DiagnosisRow(
                    id=str(uuid4()),
                    submission_id=submission_id,
                    error_type=item.error_type,
                    location=item.location,
                    root_cause=item.root_cause,
                    correction=item.correction,
                    evidence_ids=",".join(item.evidence_ids),
                    confidence=item.confidence,
                )
            )
    except Exception as exc:
        failed.append(f"reasoning: {exc}")

    try:
        rubric = db.query(Rubric).filter(Rubric.lab_id == lab.id).one_or_none()
        criteria = []
        if rubric is not None:
            criteria = (
                db.query(Criterion).filter(Criterion.rubric_id == rubric.id).order_by(Criterion.position).all()
            )
        if provider_name in {"local", "api"} and provider is not None:
            scores = grade_with_local_model(
                provider,
                criteria,
                representations,
                submission_evidence + knowledge,
                lab.expected_solution,
            )
        elif provider_name == "mock" and provider is not None:
            scores = propose_scores(criteria, representations, submission_evidence + knowledge, demo)
        else:
            raise RuntimeError("Assessment provider is unavailable; no score proposal was generated.")
        for score in scores:
            instructor_score = instructor_scores.get(score.criterion_id)
            if instructor_score is not None:
                score.marks, score.reason, score.confidence, score.needs_review = instructor_score
            db.add(
                ScoreRow(
                    id=str(uuid4()),
                    submission_id=submission_id,
                    criterion_id=score.criterion_id,
                    marks=score.marks,
                    max_marks=score.max_marks,
                    reason=score.reason,
                    confidence=score.confidence,
                    needs_review=score.needs_review,
                )
            )
    except Exception as exc:
        failed.append(f"assessment: {exc}")

    try:
        if provider_name in {"local", "api"} and provider is not None:
            feedback = draft_feedback_with_local_model(
                provider,
                diagnoses,
                submission_evidence,
                knowledge,
                representations,
                demo,
            )
        else:
            feedback = make_feedback(diagnoses, knowledge, demo)
    except Exception as exc:
        failed.append(f"feedback draft: {exc}; deterministic feedback retained for instructor review")
        feedback = make_feedback(diagnoses, knowledge, demo)
    try:
        submission.feedback_hint = feedback.hint
        submission.feedback_explanation = feedback.explanation
        submission.feedback_solution = feedback.solution
        if submission.released_level not in {"hint", "explanation", "solution"}:
            submission.released_level = "hint"
    except Exception as exc:
        failed.append(f"feedback: {exc}")

    try:
        _run_integrity(db, submission, artifacts, failed)
    except Exception as exc:
        failed.append(f"integrity: {exc}")

    db.query(DiagnosisRow).filter(DiagnosisRow.submission_id == submission_id).delete(synchronize_session=False)
    db.query(EvidenceRow).filter(EvidenceRow.submission_id == submission_id).delete(synchronize_session=False)
    db.query(ScoreRow).filter(ScoreRow.submission_id == submission_id).delete(synchronize_session=False)
    db.query(IntegrityFlagRow).filter(IntegrityFlagRow.submission_id == submission_id).delete(
        synchronize_session=False
    )
    submission.failed_modules = json.dumps(failed)
    submission.status = "done" if representations or not artifacts else "failed"


def _run_integrity(db: Session, submission: Submission, artifacts: list[Artifact], failed: list[str]) -> None:
    image_needed = any(Path(item.stored_path).suffix.lower() in IMAGE_SUFFIXES for item in artifacts)
    if image_needed and not imagehash_available():
        failed.append("integrity_images: imagehash is not installed, so pictures were not compared")

    def pack(item: Artifact, submission_id: str) -> dict:
        path = Path(item.stored_path)
        image_hash = None
        if path.suffix.lower() in IMAGE_SUFFIXES and imagehash_available():
            image_hash = image_fingerprint(path)
        return {
            "artifact_id": item.id,
            "submission_id": submission_id,
            "text": item.text_content or "",
            "path": str(path),
            "image_hash": image_hash,
        }

    current = [pack(item, submission.id) for item in artifacts]
    peer_rows = (
        db.query(Artifact, Submission.id)
        .join(Submission, Submission.id == Artifact.submission_id)
        .filter(Submission.lab_id == submission.lab_id, Submission.id != submission.id)
        .all()
    )
    peers = [pack(artifact, peer_submission_id) for artifact, peer_submission_id in peer_rows]
    for flag in screen_artifacts(current, peers):
        db.add(
            IntegrityFlagRow(
                id=str(uuid4()),
                submission_id=submission.id,
                artifact_id=flag.artifact_id,
                kind=flag.kind,
                likelihood=flag.likelihood,
                candidate_source=flag.candidate_source,
                matched_region=flag.matched_region,
                similarity=flag.similarity,
                confidence=flag.confidence,
                experimental_tool=flag.experimental_tool,
                note=flag.note,
            )
        )


def failed_modules(submission: Submission) -> list[str]:
    return _loads(submission.failed_modules)
