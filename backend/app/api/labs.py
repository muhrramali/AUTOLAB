"""Labs and rubrics."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_instructor
from app.db.models import AuditLog, Criterion, Lab, Rubric, ScoreRow, User
from app.db.session import get_db
from app.modules.vision.families import FAMILIES, TIERS
from app.schemas.api import LabIn, RubricIn
from app.schemas.responses import CriterionOut, LabOut

router = APIRouter(prefix="/labs", tags=["labs"])


def _lab_out(db: Session, lab: Lab) -> LabOut:
    rubric = db.query(Rubric).filter(Rubric.lab_id == lab.id).one_or_none()
    criteria = []
    if rubric is not None:
        criteria = db.query(Criterion).filter(Criterion.rubric_id == rubric.id).order_by(Criterion.position).all()
    return LabOut(
        id=lab.id,
        code=lab.code,
        title=lab.title,
        domain=lab.domain,
        artifact_family=lab.artifact_family,
        verification_tier=lab.verification_tier,
        expected_solution=lab.expected_solution,
        criteria=[
            CriterionOut(
                id=item.id,
                name=item.name,
                description=item.description,
                max_marks=item.max_marks,
                position=item.position,
            )
            for item in criteria
        ],
    )


def _check_lab_fields(body: LabIn) -> None:
    if body.artifact_family not in FAMILIES:
        allowed = ", ".join(FAMILIES)
        raise HTTPException(status_code=400, detail=f"artifact_family must be one of: {allowed}.")
    if body.verification_tier not in TIERS:
        allowed = ", ".join(TIERS)
        raise HTTPException(status_code=400, detail=f"verification_tier must be one of: {allowed}.")


@router.get("", response_model=list[LabOut])
def list_labs(db: Session = Depends(get_db), _: User = Depends(current_user)) -> list[LabOut]:
    labs = db.query(Lab).order_by(Lab.code).all()
    return [_lab_out(db, lab) for lab in labs]


@router.get("/{lab_id}", response_model=LabOut)
def get_lab(lab_id: str, db: Session = Depends(get_db), _: User = Depends(current_user)) -> LabOut:
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="Lab not found.")
    return _lab_out(db, lab)


@router.post("", response_model=LabOut)
def create_lab(body: LabIn, db: Session = Depends(get_db), user: User = Depends(require_instructor)) -> LabOut:
    _check_lab_fields(body)
    code = body.code.strip()
    if db.query(Lab).filter(Lab.code == code).first():
        raise HTTPException(status_code=409, detail="A lab with that code already exists.")
    lab = Lab(
        id=str(uuid4()),
        code=code,
        title=body.title.strip(),
        domain=body.domain.strip(),
        artifact_family=body.artifact_family,
        verification_tier=body.verification_tier,
        expected_solution=body.expected_solution.strip(),
    )
    rubric = Rubric(id=str(uuid4()), lab_id=lab.id)
    incoming = body.criteria or []
    if not incoming:
        incoming_data = [
            {
                "name": "Overall correctness",
                "description": "How closely the file matches the expected solution.",
                "max_marks": 10,
                "position": 0,
            }
        ]
    else:
        incoming_data = [item.model_dump() for item in incoming]
    db.add(lab)
    db.add(rubric)
    for index, item in enumerate(incoming_data):
        db.add(
            Criterion(
                id=str(uuid4()),
                rubric_id=rubric.id,
                name=item["name"],
                description=item.get("description") or "",
                max_marks=item["max_marks"],
                position=item.get("position") or index,
            )
        )
    db.add(AuditLog(id=str(uuid4()), actor_id=user.id, action="create_lab", detail=code))
    db.commit()
    return _lab_out(db, lab)


@router.put("/{lab_id}/rubric", response_model=LabOut)
def replace_rubric(
    lab_id: str,
    body: RubricIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_instructor),
) -> LabOut:
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="Lab not found.")
    if not body.criteria:
        raise HTTPException(status_code=400, detail="A rubric needs at least one criterion.")
    rubric = db.query(Rubric).filter(Rubric.lab_id == lab.id).one_or_none()
    if rubric is None:
        rubric = Rubric(id=str(uuid4()), lab_id=lab.id)
        db.add(rubric)
        db.flush()
    existing = db.query(Criterion).filter(Criterion.rubric_id == rubric.id).order_by(Criterion.position).all()
    for index, item in enumerate(body.criteria):
        if index < len(existing):
            row = existing[index]
            row.name = item.name
            row.description = item.description
            row.max_marks = item.max_marks
            row.position = item.position or index
        else:
            db.add(
                Criterion(
                    id=str(uuid4()),
                    rubric_id=rubric.id,
                    name=item.name,
                    description=item.description,
                    max_marks=item.max_marks,
                    position=item.position or index,
                )
            )
    for leftover in existing[len(body.criteria) :]:
        used = db.query(ScoreRow).filter(ScoreRow.criterion_id == leftover.id).first()
        if used is not None:
            raise HTTPException(
                status_code=409,
                detail="A criterion that already has marks cannot be removed. Edit it instead.",
            )
        db.delete(leftover)
    db.add(AuditLog(id=str(uuid4()), actor_id=user.id, action="update_rubric", detail=lab.code))
    db.commit()
    return _lab_out(db, lab)
