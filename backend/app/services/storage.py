"""Save uploads on disk after checking type and size.

Student files are stored. They are never executed.
"""

from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import get_settings
from app.modules.vision.families import ALLOWED_SUFFIXES


def read_checked_uploads(files: list[UploadFile]) -> list[tuple[str, bytes, str]]:
    """Return (original name, bytes, media type). Raise ValueError with a clear message."""
    if not files:
        raise ValueError("Choose at least one file.")
    if len(files) > 10:
        raise ValueError("A submission can include at most 10 files.")
    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    checked: list[tuple[str, bytes, str]] = []
    for upload in files:
        name = Path(upload.filename or "").name
        suffix = Path(name).suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            shown = suffix or "no extension"
            raise ValueError(f"{name or 'file'} uses {shown}, which AutoLab does not accept.")
        data = upload.file.read()
        if not data:
            raise ValueError(f"{name} is empty.")
        if len(data) > max_bytes:
            raise ValueError(f"{name} is larger than {settings.max_upload_mb} MB.")
        checked.append((name, data, upload.content_type or ""))
    return checked


def write_upload(submission_id: str, name: str, data: bytes) -> Path:
    root = get_settings().resolved_upload_dir() / submission_id
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{uuid4().hex}{Path(name).suffix.lower()}"
    target.write_bytes(data)
    return target
