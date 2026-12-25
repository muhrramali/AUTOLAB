"""Store course notes as chunks the search module can read."""

from uuid import uuid4

from sqlalchemy.orm import Session

from app.db.models import KnowledgeChunk
from app.modules.retrieval.search import chunk_by_heading


def replace_lab_chunks(db: Session, lab_id: str, source: str, markdown: str) -> int:
    """Replace one source for one lab. Returns how many chunks were saved."""
    db.query(KnowledgeChunk).filter(
        KnowledgeChunk.lab_id == lab_id,
        KnowledgeChunk.source == source,
    ).delete(synchronize_session=False)
    saved = 0
    for page, (heading, body) in enumerate(chunk_by_heading(markdown), start=1):
        db.add(
            KnowledgeChunk(
                id=str(uuid4()),
                lab_id=lab_id,
                source=source,
                page=page,
                heading=heading[:255],
                text=body,
            )
        )
        saved += 1
    return saved
