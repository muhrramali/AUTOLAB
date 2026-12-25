"""Reads settings from the environment and the project .env file.

Student work never goes to an outside API unless AUTOLAB_ALLOW_EXTERNAL_API=1.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def repo_root() -> Path:
    """Find the project folder that contains backend/ and knowledge_base/."""
    backend_dir = Path(__file__).resolve().parents[2]
    if (backend_dir.parent / "knowledge_base").exists():
        return backend_dir.parent
    return backend_dir


class Settings(BaseSettings):
    # Extra keys in the old .env (port, share, passwords) are ignored, not errors.
    model_config = SettingsConfigDict(
        env_file=(str(repo_root() / ".env"), ".env"),
        env_prefix="AUTOLAB_",
        extra="ignore",
    )

    database_url: str = ""
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 720
    provider: str = "mock"
    max_upload_mb: int = 10
    upload_dir: str = ""
    knowledge_dir: str = ""
    # 1 runs the pipeline before the upload response returns. 0 runs it after.
    pipeline_sync: bool = False
    enable_ocr: bool = False
    allow_external_api: bool = False
    api_base: str = ""
    api_key: str = ""
    api_model: str = ""
    ollama_base_url: str = "http://127.0.0.1:11434"
    local_vlm_model: str = "moondream:1.8b"
    local_grade_model: str = "qwen3:1.7b"
    max_knowledge_upload_mb: int = 200
    review_confidence: float = 0.6
    teacher_password: str = ""
    student_password: str = ""

    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        path = (repo_root() / "backend" / "autolab.db").as_posix()
        return f"sqlite:///{path}"

    def resolved_upload_dir(self) -> Path:
        if self.upload_dir:
            return Path(self.upload_dir)
        return repo_root() / "backend" / "storage"

    def resolved_knowledge_dir(self) -> Path:
        if self.knowledge_dir:
            return Path(self.knowledge_dir)
        return repo_root() / "knowledge_base"


@lru_cache
def get_settings() -> Settings:
    return Settings()
