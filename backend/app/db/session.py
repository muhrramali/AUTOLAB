"""SQLite session. The same code works with PostgreSQL if the URL changes."""

from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.models import Base


def _engine():
    url = get_settings().resolved_database_url()
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(engine, "connect")
        def set_busy_timeout(connection, _record) -> None:
            connection.execute("PRAGMA busy_timeout = 30000")

        return engine
    return create_engine(url)


engine = _engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    if engine.dialect.name == "sqlite":
        with engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA journal_mode=WAL")
            connection.commit()
    Base.metadata.create_all(bind=engine)
    submission_columns = {column["name"] for column in inspect(engine).get_columns("submissions")}
    if "grade_released" not in submission_columns:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "ALTER TABLE submissions ADD COLUMN grade_released BOOLEAN NOT NULL DEFAULT FALSE"
            )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
