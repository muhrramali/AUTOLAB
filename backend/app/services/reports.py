"""Build the student view and the instructor view of one submission."""

from sqlalchemy.orm import Session

from app.db.models import (
    Artifact,
    Criterion,
    DiagnosisRow,
    EvidenceRow,
    IntegrityFlagRow,
    ScoreRow,
    Submission,
)
from app.modules.feedback.release import visible_feedback
from app.schemas.contracts import Feedback
from app.services.pipeline import failed_modules


def _evidence_map(db: Session, submission_id: str) -> dict[str, EvidenceRow]:
    rows = db.query(EvidenceRow).filter(EvidenceRow.submission_id == submission_id).all()
    return {row.id: row for row in rows}


def _diagnoses(db: Session, submission: Submission) -> list[dict]:
    evidence = _evidence_map(db, submission.id)
    items = []
    for row in db.query(DiagnosisRow).filter(DiagnosisRow.submission_id == submission.id).all():
        quotes = []
        for evidence_id in [part for part in row.evidence_ids.split(",") if part]:
            source = evidence.get(evidence_id)
            if source is None:
                continue
            quotes.append(
                {
                    "id": source.id,
                    "kind": source.kind,
                    "source": source.source,
                    "page_or_region": source.page_or_region,
                    "excerpt": source.excerpt,
                }
            )
        items.append(
            {
                "id": row.id,
                "error_type": row.error_type,
                "location": row.location,
                "root_cause": row.root_cause,
                "correction": row.correction,
                "confidence": row.confidence,
                "evidence": quotes,
            }
        )
    return items


def _scores(db: Session, submission_id: str) -> list[dict]:
    rows = (
        db.query(ScoreRow, Criterion)
        .join(Criterion, Criterion.id == ScoreRow.criterion_id)
        .filter(ScoreRow.submission_id == submission_id)
        .all()
    )
    return [
        {
            "id": score.id,
            "criterion_id": score.criterion_id,
            "name": criterion.name,
            "marks": score.marks,
            "max_marks": score.max_marks,
            "reason": score.reason,
            "confidence": score.confidence,
            "needs_review": score.needs_review,
        }
        for score, criterion in rows
    ]


def _feedback_payload(submission: Submission, hide_unreleased: bool) -> dict:
    feedback = Feedback(
        hint=submission.feedback_hint,
        explanation=submission.feedback_explanation,
        solution=submission.feedback_solution,
        released_level="hint",
    )
    if hide_unreleased:
        return visible_feedback(feedback, submission.released_level)
    return {
        "released_level": submission.released_level,
        "hint": feedback.hint,
        "explanation": feedback.explanation,
        "solution": feedback.solution,
    }


def build_student_report(db: Session, submission: Submission) -> dict:
    """Feedback the student is allowed to see. Integrity flags are not included."""
    grade_released = submission.grade_released
    return {
        "id": submission.id,
        "lab_id": submission.lab_id,
        "status": submission.status,
        "demo_label": submission.demo_label,
        "failed_modules": failed_modules(submission),
        "artifacts": [
            {"id": item.id, "original_name": item.original_name, "representation": item.representation_json}
            for item in db.query(Artifact).filter(Artifact.submission_id == submission.id).all()
        ],
        "diagnoses": _diagnoses(db, submission),
        "grade_status": "released" if grade_released else "awaiting_instructor",
        "scores": _scores(db, submission.id) if grade_released else [],
        "feedback": _feedback_payload(submission, hide_unreleased=True),
    }


def build_instructor_report(db: Session, submission: Submission) -> dict:
    """Full report, including integrity flags for human review."""
    report = build_student_report(db, submission)
    report["scores"] = _scores(db, submission.id)
    report["feedback"] = _feedback_payload(submission, hide_unreleased=False)
    report["grade_status"] = (
        "released" if submission.grade_released else "awaiting_instructor"
    )
    report["integrity_flags"] = [
        {
            "id": row.id,
            "artifact_id": row.artifact_id,
            "kind": row.kind,
            "likelihood": row.likelihood,
            "candidate_source": row.candidate_source,
            "matched_region": row.matched_region,
            "similarity": row.similarity,
            "confidence": row.confidence,
            "experimental_tool": row.experimental_tool,
            "note": row.note,
        }
        for row in db.query(IntegrityFlagRow).filter(IntegrityFlagRow.submission_id == submission.id).all()
    ]
    return report
