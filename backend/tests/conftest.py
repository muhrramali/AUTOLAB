"""Point tests at a temporary database before the app is imported."""

import os
import tempfile
from pathlib import Path

_root = Path(tempfile.mkdtemp(prefix="autolab-test-"))
os.environ["AUTOLAB_DATABASE_URL"] = "sqlite:///" + (_root / "test.db").as_posix()
os.environ["AUTOLAB_UPLOAD_DIR"] = str(_root / "uploads")
os.environ["AUTOLAB_KNOWLEDGE_DIR"] = str(_root / "knowledge")
os.environ["AUTOLAB_PROVIDER"] = "mock"
os.environ["AUTOLAB_JWT_SECRET"] = "test-secret-value"
os.environ["AUTOLAB_PIPELINE_SYNC"] = "true"
os.environ["AUTOLAB_TEACHER_PASSWORD"] = "InstructorPass1"
os.environ["AUTOLAB_ALLOW_EXTERNAL_API"] = "false"
(_root / "knowledge").mkdir(parents=True, exist_ok=True)
