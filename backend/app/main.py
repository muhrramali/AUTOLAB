"""AutoLab API. Mock mode needs no GPU."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, knowledge, labs, submissions
from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.db.session import SessionLocal, init_db
from app.seed import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    init_db()
    get_settings().resolved_upload_dir().mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        seed_if_empty(db)
        db.commit()
    finally:
        db.close()
    yield


app = FastAPI(title="AutoLab", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(labs.router)
app.include_router(submissions.router)
app.include_router(knowledge.router)


@app.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "provider": settings.provider,
        "demo_mode": settings.provider.strip().lower() == "mock",
        "vision_model": settings.local_vlm_model if settings.provider.strip().lower() == "local" else None,
        "grading_model": settings.local_grade_model if settings.provider.strip().lower() == "local" else None,
    }
