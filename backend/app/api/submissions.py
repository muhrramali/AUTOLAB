"""Upload work and read reports."""

import json
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import current_user, load_submission, require_instructor
from app.core.config import get_settings
from app.db.models import Artifact, AuditLog, Criterion, Lab, ReviewRow, ScoreRow, Submission, User
from app.db.session import SessionLocal, get_db
from app.schemas.api import AnalyzeIn, ReviewIn
from app.schemas.responses import SubmissionStatusOut
from app.services.pipeline import execute_pipeline, failed_modules
from app.services.reports import build_instructor_report, build_student_report
from app.services.storage import read_checked_uploads, write_upload

router = APIRouter(prefix="/submissions", tags=["submissions"])


def run_submission_job(submission_id: str, artifact_ids: set[str] | None = None) -> None:
    """Background run. Uses its own database session."""
    db = SessionLocal()
    try:
        execute_pipeline(db, submission_id, artifact_ids)
        db.commit()
    except Exception as exc:
        db.rollback()
        row = db.get(Submission, submission_id)
        if row is not None:
            row.status = "failed"
            row.failed_modules = json.dumps([f"pipeline: {exc}"])
            db.commit()
    finally:
        db.close()


def _status(row: Submission) -> SubmissionStatusOut:
    created = row.created_at.isoformat() if row.created_at else ""
    return SubmissionStatusOut(
        id=row.id,
        lab_id=row.lab_id,
        status=row.status,
        failed_modules=failed_modules(row),
        demo_label=row.demo_label,
        created_at=created,
    )


@router.post("", response_model=SubmissionStatusOut)
def create_submission(
    background: BackgroundTasks,
    lab_id: str = Form(...),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> SubmissionStatusOut:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Only a student account can submit work.")
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="Lab not found.")
    try:
        checked = read_checked_uploads(files)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    submission = Submission(id=str(uuid4()), lab_id=lab.id, student_id=user.id, status="queued")
    db.add(submission)
    for name, data, media_type in checked:
        path = write_upload(submission.id, name, data)
        text = ""
        if path.suffix.lower() in {".txt", ".md", ".py", ".log", ".csv", ".json", ".ino", ".sql", ".v"}:
            text = data.decode("utf-8", errors="replace")
        db.add(
            Artifact(
                id=str(uuid4()),
                submission_id=submission.id,
                original_name=name,
                stored_path=str(path),
                media_type=media_type,
                text_content=text,
            )
        )
    db.add(AuditLog(id=str(uuid4()), actor_id=user.id, action="submit", detail=submission.id))
    db.commit()
    if get_settings().pipeline_sync:
        execute_pipeline(db, submission.id)
        db.commit()
        db.refresh(submission)
    else:
        background.add_task(run_submission_job, submission.id)
    return _status(submission)


@router.get("", response_model=list[dict])
def list_submissions(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    query = db.query(Submission, User, Lab).join(User, User.id == Submission.student_id).join(Lab, Lab.id == Submission.lab_id)
    if user.role != "instructor":
        query = query.filter(Submission.student_id == user.id)
    rows = query.order_by(Submission.created_at.desc()).all()
    return [
        {
            **_status(submission).model_dump(),
            "student_email": account.email if user.role == "instructor" else "",
            "lab_code": lab.code,
            "lab_title": lab.title,
        }
        for submission, account, lab in rows
    ]


@router.get("/{submission_id}", response_model=SubmissionStatusOut)
def get_submission(
    submission_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> SubmissionStatusOut:
    return _status(load_submission(db, submission_id, user))


@router.get("/{submission_id}/report/student")
def student_report(
    submission_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    submission = load_submission(db, submission_id, user)
    if user.role != "instructor" and submission.student_id != user.id:
        raise HTTPException(status_code=403, detail="You cannot open another student's submission.")
    return build_student_report(db, submission)


@router.get("/{submission_id}/report/instructor")
def instructor_report(
    submission_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_instructor),
) -> dict:
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found.")
    return build_instructor_report(db, submission)


@router.post("/{submission_id}/analyze", response_model=SubmissionStatusOut)
def analyze_submission(
    submission_id: str,
    body: AnalyzeIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(require_instructor),
) -> SubmissionStatusOut:
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found.")
    if submission.status in {"queued", "running"}:
        raise HTTPException(status_code=409, detail="This submission is already being analyzed.")
    artifact_ids = None
    if body.artifact_id is not None:
        artifact = (
            db.query(Artifact)
            .filter(Artifact.id == body.artifact_id, Artifact.submission_id == submission_id)
            .one_or_none()
        )
        if artifact is None:
            raise HTTPException(status_code=404, detail="Artifact not found in this submission.")
        artifact_ids = {artifact.id}

    submission.status = "queued"
    submission.released_level = "hint"
    submission.grade_released = False
    db.add(
        ReviewRow(
            id=str(uuid4()),
            submission_id=submission.id,
            instructor_id=user.id,
            comment="New analysis results require instructor review before grade release.",
            approved=False,
        )
    )
    action = "reanalyze_all" if artifact_ids is None else "reanalyze_artifact"
    detail = submission.id if artifact_ids is None else f"{submission.id}:{body.artifact_id}"
    db.add(AuditLog(id=str(uuid4()), actor_id=user.id, action=action, detail=detail))
    db.commit()
    if get_settings().pipeline_sync:
        execute_pipeline(db, submission_id, artifact_ids)
        db.commit()
        db.refresh(submission)
    else:
        background.add_task(run_submission_job, submission_id, artifact_ids)
    return _status(submission)


@router.post("/{submission_id}/review")
def review_submission(
    submission_id: str,
    body: ReviewIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_instructor),
) -> dict:
    submission = db.get(Submission, submission_id)
    if submission is None:
        raise HTTPException(status_code=404, detail="Submission not found.")
    if body.feedback is not None and not body.approved:
        raise HTTPException(
            status_code=400,
            detail="Feedback edits can only be released with an approved instructor review.",
        )
    if body.released_level is not None:
        if body.released_level not in {"hint", "explanation", "solution"}:
            raise HTTPException(status_code=400, detail="released_level must be hint, explanation, or solution.")
        submission.released_level = body.released_level
    if body.feedback is not None:
        submission.feedback_hint = body.feedback.hint.strip()
        submission.feedback_explanation = body.feedback.explanation.strip()
        submission.feedback_solution = body.feedback.solution.strip()
    submission.grade_released = body.approved
    for item in body.scores:
        score = (
            db.query(ScoreRow)
            .filter(ScoreRow.submission_id == submission.id, ScoreRow.criterion_id == item.criterion_id)
            .one_or_none()
        )
        if score is None:
            raise HTTPException(status_code=404, detail="That criterion is not on this submission.")
        criterion = db.get(Criterion, item.criterion_id)
        if criterion is not None and item.marks > criterion.max_marks:
            raise HTTPException(status_code=400, detail=f"Marks cannot be above {criterion.max_marks}.")
        score.marks = item.marks
        score.needs_review = not body.approved
        score.reason = f"Instructor set this mark. {body.comment}".strip()
    for score in db.query(ScoreRow).filter(ScoreRow.submission_id == submission.id).all():
        score.needs_review = not body.approved
    db.add(
        ReviewRow(
            id=str(uuid4()),
            submission_id=submission.id,
            instructor_id=user.id,
            comment=body.comment,
            approved=body.approved,
        )
    )
    db.add(AuditLog(id=str(uuid4()), actor_id=user.id, action="review", detail=submission.id))
    db.commit()
    return build_instructor_report(db, submission)
