"""Add course notes for one lab."""

from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import require_instructor
from app.core.config import get_settings
from app.db.models import AuditLog, Lab, User
from app.db.session import get_db
from app.modules.retrieval.ingest import replace_lab_chunks
from app.modules.vision.extract import read_text_bytes

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.post("/ingest")
def ingest(
    lab_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_instructor),
) -> dict:
    lab = db.get(Lab, lab_id)
    if lab is None:
        raise HTTPException(status_code=404, detail="Lab not found.")
    name = Path(file.filename or "notes.md").name
    suffix = Path(name).suffix.lower()
    if suffix not in {".md", ".txt", ".pdf", ".docx"}:
        raise HTTPException(status_code=400, detail="Course material must be .md, .txt, .pdf, or .docx.")
    settings = get_settings()
    max_bytes = settings.max_knowledge_upload_mb * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Course material is larger than {settings.max_knowledge_upload_mb} MB.",
        )
    try:
        text = read_text_bytes(data, suffix).strip()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not extract course material: {exc}") from exc
    if not text:
        if suffix == ".pdf":
            raise HTTPException(
                status_code=400,
                detail=(
                    "No selectable text was found in this PDF. If it is a scan, run OCR to make it searchable "
                    "before adding it as course material."
                ),
            )
        raise HTTPException(status_code=400, detail="No readable text was found in the course material.")
    saved = replace_lab_chunks(db, lab.id, name, text)
    db.add(AuditLog(id=str(uuid4()), actor_id=user.id, action="ingest_knowledge", detail=f"{lab.code}:{name}"))
    db.commit()
    return {"lab_id": lab.id, "source": name, "chunks": saved}
