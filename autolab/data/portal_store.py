"""Private assignment and submission storage for the student/teacher portals."""
from __future__ import annotations

import csv
import hashlib
import json
import secrets
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from autolab import config

FAMILY_EXTENSIONS = {
    "CODE": {".py", ".c", ".h", ".cpp", ".java", ".txt"},
    "EMB": {".ino", ".c", ".h", ".cpp", ".txt", ".csv"},
    "DATA": {".csv", ".ipynb", ".py", ".json", ".xlsx"},
    "DOC": {".pdf", ".docx", ".txt", ".md"},
    "CIRC": {".png", ".jpg", ".jpeg", ".pdf"},
    "NET": {".graphml", ".csv", ".txt", ".png", ".jpg", ".jpeg"},
}
REFERENCE_EXTENSIONS = {
    ".c", ".cpp", ".csv", ".docx", ".graphml", ".h", ".ino", ".ipynb",
    ".java", ".jpeg", ".jpg", ".json", ".md", ".pdf", ".png", ".py",
    ".txt", ".xlsx",
}
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_FILES_PER_SUBMISSION = 10
MAX_TOTAL_SUBMISSION_BYTES = 100 * 1024 * 1024
PASSWORD_HASH_ITERATIONS = 600_000
SESSION_TTL_SECONDS = 12 * 60 * 60


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _secret_hash(secret: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", secret.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    return (
        f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}$"
        f"{salt.hex()}${digest.hex()}"
    )


def _verify_secret(secret: str, encoded_hash: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = encoded_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256",
            secret.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(rounds),
        ).hex()
    except (ValueError, TypeError):
        return False
    return secrets.compare_digest(candidate, digest_hex)


def _file_path(upload) -> Path | None:
    if upload is None:
        return None
    if isinstance(upload, (str, Path)):
        return Path(upload)
    name = getattr(upload, "name", None)
    return Path(name) if name else None


def _file_paths(uploads) -> list[Path]:
    if uploads is None:
        return []
    if isinstance(uploads, (str, Path)) or getattr(uploads, "name", None):
        uploads = [uploads]
    paths = [_file_path(upload) for upload in uploads]
    return [path for path in paths if path is not None]


class PortalStore:
    """SQLite metadata with unexpanded uploads stored under ignored data/raw/."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root is not None else config.RAW_DIR / "portal"
        self.db_path = self.root / "portal.sqlite3"
        self.files_dir = self.root / "files"
        self.root.mkdir(parents=True, exist_ok=True)
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _db(self):
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._db() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS assignments (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    course TEXT NOT NULL,
                    family TEXT NOT NULL,
                    instructions TEXT NOT NULL,
                    rubric TEXT NOT NULL,
                    grading_rubric_json TEXT NOT NULL DEFAULT '[]',
                    automatic_grading INTEGER NOT NULL DEFAULT 0,
                    auto_release INTEGER NOT NULL DEFAULT 0,
                    openai_opt_in INTEGER NOT NULL DEFAULT 0,
                    due_at TEXT,
                    status TEXT NOT NULL CHECK (status IN ('draft', 'published')),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS assignment_files (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id)
                        ON DELETE CASCADE,
                    original_name TEXT NOT NULL,
                    storage_path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS submissions (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL,
                    receipt_hash TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (
                        status IN ('submitted', 'reviewed', 'released')
                    ),
                    teacher_score REAL,
                    teacher_feedback TEXT NOT NULL DEFAULT '',
                    feedback_is_automated INTEGER NOT NULL DEFAULT 0,
                    submitted_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS student_accounts (
                    student_id TEXT PRIMARY KEY COLLATE NOCASE,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL DEFAULT '',
                    password_hash TEXT,
                    created_at TEXT NOT NULL,
                    activated_at TEXT
                );
                CREATE TABLE IF NOT EXISTS student_activation_codes (
                    student_id TEXT PRIMARY KEY COLLATE NOCASE
                        REFERENCES student_accounts(student_id)
                        ON DELETE CASCADE,
                    token_hash TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    role TEXT NOT NULL CHECK (role IN ('student', 'teacher')),
                    subject TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS submission_files (
                    id TEXT PRIMARY KEY,
                    submission_id TEXT NOT NULL REFERENCES submissions(id)
                        ON DELETE CASCADE,
                    original_name TEXT NOT NULL,
                    storage_path TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    sha256 TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS submission_analyses (
                    submission_id TEXT PRIMARY KEY REFERENCES submissions(id)
                        ON DELETE CASCADE,
                    status TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS submissions_assignment_idx
                    ON submissions(assignment_id, submitted_at);
                CREATE INDEX IF NOT EXISTS sessions_expiry_idx
                    ON auth_sessions(expires_at);
                """
            )
            submission_columns = {
                row["name"]
                for row in db.execute("PRAGMA table_info(submissions)").fetchall()
            }
            assignment_columns = {
                row["name"]
                for row in db.execute("PRAGMA table_info(assignments)").fetchall()
            }
            assignment_migrations = {
                "grading_rubric_json": (
                    "TEXT NOT NULL DEFAULT '[]'"
                ),
                "automatic_grading": "INTEGER NOT NULL DEFAULT 0",
                "auto_release": "INTEGER NOT NULL DEFAULT 0",
                "openai_opt_in": "INTEGER NOT NULL DEFAULT 0",
            }
            for column, definition in assignment_migrations.items():
                if column not in assignment_columns:
                    db.execute(
                        f"ALTER TABLE assignments ADD COLUMN {column} {definition}"
                    )
            if "integrity_notes" not in submission_columns:
                db.execute(
                    "ALTER TABLE submissions ADD COLUMN integrity_notes "
                    "TEXT NOT NULL DEFAULT ''"
                )
            if "feedback_is_automated" not in submission_columns:
                db.execute(
                    "ALTER TABLE submissions ADD COLUMN feedback_is_automated "
                    "INTEGER NOT NULL DEFAULT 0"
                )

    def import_student_roster(self, csv_path: str | Path) -> list[dict[str, str]]:
        """Create inactive student accounts and return one-time activation codes."""
        path = Path(csv_path)
        if not path.is_file() or path.suffix.lower() != ".csv":
            raise ValueError("Choose a readable CSV roster file.")
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            required = {"student_id", "name", "email"}
            headers = {str(value).strip().lower() for value in (reader.fieldnames or [])}
            if not required.issubset(headers):
                raise ValueError(
                    "Roster CSV must have student_id,name,email columns."
                )
            header_map = {
                str(value).strip().lower(): value for value in reader.fieldnames or []
            }
            records = []
            for row_number, row in enumerate(reader, start=2):
                record = {
                    key: (row.get(source) or "").strip()
                    for key, source in header_map.items()
                }
                student_id = record["student_id"]
                name = record["name"]
                email = record["email"]
                if (
                    not student_id
                    or len(student_id) > 64
                    or any(not character.isprintable() for character in student_id)
                ):
                    raise ValueError(
                        f"Roster row {row_number} has an invalid student_id."
                    )
                if not name or len(name) > 160:
                    raise ValueError(
                        f"Roster row {row_number} must include a name (max 160 characters)."
                    )
                if len(email) > 254 or (email and "@" not in email):
                    raise ValueError(
                        f"Roster row {row_number} has an invalid email address."
                    )
                records.append(
                    {"student_id": student_id, "name": name, "email": email}
                )
                if len(records) > 5000:
                    raise ValueError("A roster may contain at most 5,000 students.")
        return self.add_roster_students(records)

    def add_roster_students(
        self, records: list[dict[str, str]]
    ) -> list[dict[str, str]]:
        if not records:
            raise ValueError("The roster contains no student records.")
        normalized = []
        seen_ids = set()
        for row in records:
            student_id = str(row.get("student_id", "")).strip()
            name = str(row.get("name", "")).strip()
            email = str(row.get("email", "")).strip()
            key = student_id.casefold()
            if (
                not student_id
                or len(student_id) > 64
                or any(not character.isprintable() for character in student_id)
            ):
                raise ValueError("Roster contains an invalid student_id.")
            if not name or len(name) > 160:
                raise ValueError("Every roster student needs a name.")
            if len(email) > 254 or (email and "@" not in email):
                raise ValueError(f"Invalid email address for student {student_id}.")
            if key in seen_ids:
                raise ValueError(f"Duplicate student_id in roster: {student_id}.")
            seen_ids.add(key)
            normalized.append((student_id, name, email))

        created = []
        now = datetime.now(timezone.utc)
        expiry = (now + timedelta(days=7)).isoformat()
        with self._db() as db:
            for student_id, name, email in normalized:
                exists = db.execute(
                    "SELECT 1 FROM student_accounts WHERE student_id = ?",
                    (student_id,),
                ).fetchone()
                if exists:
                    raise ValueError(
                        f"Student account already exists: {student_id}."
                    )
            for student_id, name, email in normalized:
                token = secrets.token_urlsafe(24)
                db.execute(
                    """INSERT INTO student_accounts
                       (student_id, full_name, email, password_hash, created_at)
                       VALUES (?, ?, ?, NULL, ?)""",
                    (student_id, name, email, now.isoformat()),
                )
                db.execute(
                    """INSERT INTO student_activation_codes
                       (student_id, token_hash, expires_at) VALUES (?, ?, ?)""",
                    (student_id, hashlib.sha256(token.encode()).hexdigest(), expiry),
                )
                created.append(
                    {"student_id": student_id, "name": name, "activation_code": token}
                )
        return created

    def activate_student_account(
        self, student_id: str, activation_code: str, password: str
    ) -> None:
        student_id = (student_id or "").strip()
        activation_code = (activation_code or "").strip()
        if not student_id or not activation_code:
            raise ValueError("Student ID and activation code are required.")
        if len(password) < 12 or len(password) > 1024:
            raise ValueError("Password must be between 12 and 1,024 characters.")
        token_hash = hashlib.sha256(activation_code.encode()).hexdigest()
        with self._db() as db:
            row = db.execute(
                """SELECT a.student_id, c.token_hash, c.expires_at
                   FROM student_accounts a
                   JOIN student_activation_codes c
                     ON c.student_id = a.student_id
                   WHERE a.student_id = ? AND a.password_hash IS NULL""",
                (student_id,),
            ).fetchone()
            if (
                row is None
                or not secrets.compare_digest(row["token_hash"], token_hash)
                or row["expires_at"] <= _now()
            ):
                raise ValueError("Activation code is invalid, expired, or already used.")
            db.execute(
                """UPDATE student_accounts
                   SET password_hash = ?, activated_at = ?
                   WHERE student_id = ?""",
                (_secret_hash(password), _now(), student_id),
            )
            db.execute(
                "DELETE FROM student_activation_codes WHERE student_id = ?",
                (student_id,),
            )

    def authenticate_student(self, student_id: str, password: str) -> dict | None:
        with self._db() as db:
            row = db.execute(
                """SELECT student_id, full_name, password_hash
                   FROM student_accounts WHERE student_id = ?""",
                ((student_id or "").strip(),),
            ).fetchone()
        if row is None or not row["password_hash"]:
            return None
        if not _verify_secret(password or "", row["password_hash"]):
            return None
        return {"student_id": row["student_id"], "full_name": row["full_name"]}

    def create_auth_session(
        self, role: str, subject: str, ttl_seconds: int = SESSION_TTL_SECONDS
    ) -> str:
        if role not in {"student", "teacher"} or not subject or ttl_seconds <= 0:
            raise ValueError("A valid role and subject are required for a session.")
        token = secrets.token_urlsafe(32)
        expiry = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
        with self._db() as db:
            db.execute(
                "DELETE FROM auth_sessions WHERE expires_at <= ?", (_now(),)
            )
            db.execute(
                """INSERT INTO auth_sessions
                   (token_hash, role, subject, expires_at) VALUES (?, ?, ?, ?)""",
                (
                    hashlib.sha256(token.encode()).hexdigest(),
                    role,
                    subject,
                    expiry.isoformat(),
                ),
            )
        return token

    def get_auth_session(self, token: str | None) -> dict | None:
        if not token:
            return None
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._db() as db:
            row = db.execute(
                """SELECT role, subject, expires_at FROM auth_sessions
                   WHERE token_hash = ?""",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            if row["expires_at"] <= _now():
                db.execute(
                    "DELETE FROM auth_sessions WHERE token_hash = ?", (token_hash,)
                )
                return None
        return dict(row)

    def revoke_auth_session(self, token: str | None) -> None:
        if not token:
            return
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._db() as db:
            db.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?", (token_hash,)
            )

    @staticmethod
    def _metadata(path: Path) -> tuple[str, int, str]:
        if not path.is_file():
            raise ValueError(f"Upload is not a readable file: {path.name}")
        size = path.stat().st_size
        if size <= 0:
            raise ValueError(f"{path.name} is empty.")
        if size > MAX_FILE_BYTES:
            raise ValueError(
                f"{path.name} exceeds the 25 MB per-file upload limit."
            )
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return path.name, size, digest.hexdigest()

    def create_assignment(
        self,
        *,
        title: str,
        course: str,
        family: str,
        instructions: str,
        rubric: str,
        due_at: str = "",
        published: bool = False,
        reference_uploads=None,
        grading_rubric_json: str = "",
        automatic_grading: bool = False,
        auto_release: bool = False,
        openai_opt_in: bool = False,
    ) -> str:
        from autolab.grading.rubric import parse_weighted_rubric

        title, course = title.strip(), course.strip()
        instructions, rubric = instructions.strip(), rubric.strip()
        family = family.strip().upper()
        if not title or not course or not instructions:
            raise ValueError("Title, course/lab, and instructions are required.")
        if family not in FAMILY_EXTENSIONS:
            raise ValueError(f"Unsupported artifact family: {family}")
        automatic_grading = bool(automatic_grading)
        auto_release = bool(auto_release)
        openai_opt_in = bool(openai_opt_in)
        if automatic_grading and family != "DOC":
            raise ValueError("Automatic rubric grading is currently for DOC reports.")
        if auto_release and not automatic_grading:
            raise ValueError(
                "Enable automatic grading before enabling automatic feedback release."
            )
        if openai_opt_in and not automatic_grading:
            raise ValueError(
                "Enable automatic grading before opting into the OpenAI provider."
            )
        grading_rubric_json = grading_rubric_json or ""
        criteria = (
            parse_weighted_rubric(grading_rubric_json)
            if grading_rubric_json.strip()
            else []
        )
        if automatic_grading and not criteria:
            raise ValueError(
                "Automatic grading requires weighted rubric criteria totaling 100."
            )
        normalized_rubric_json = json.dumps(criteria, ensure_ascii=False)
        due_at = due_at.strip()
        if due_at:
            try:
                datetime.fromisoformat(due_at.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("Due date must be an ISO date/time.") from exc

        files = _file_paths(reference_uploads)
        if len(files) > MAX_FILES_PER_SUBMISSION:
            raise ValueError("A maximum of 10 teacher reference files is allowed.")
        for path in files:
            _, size, _ = self._metadata(path)
            if path.suffix.lower() not in REFERENCE_EXTENSIONS:
                raise ValueError(f"Unsupported reference file type: {path.name}")

        assignment_id = uuid.uuid4().hex[:12]
        assignment_dir = self.files_dir / "assignments" / assignment_id / "private"
        copied: list[tuple[Path, str, int, str]] = []
        try:
            assignment_dir.mkdir(parents=True, exist_ok=False)
            for path in files:
                original_name, size, digest = self._metadata(path)
                stored_name = f"{uuid.uuid4().hex}{path.suffix.lower()}"
                destination = assignment_dir / stored_name
                shutil.copyfile(path, destination)
                copied.append(
                    (destination, original_name, size, digest)
                )
            with self._db() as db:
                db.execute(
                    """INSERT INTO assignments
                    (id, title, course, family, instructions, rubric,
                     grading_rubric_json, automatic_grading, auto_release,
                     openai_opt_in, due_at, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        assignment_id, title, course, family, instructions,
                        rubric, normalized_rubric_json, int(automatic_grading),
                        int(auto_release), int(openai_opt_in), due_at or None,
                        "published" if published else "draft", _now(),
                    ),
                )
                for destination, original_name, size, digest in copied:
                    db.execute(
                        """INSERT INTO assignment_files
                        (id, assignment_id, original_name, storage_path,
                         size_bytes, sha256)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            uuid.uuid4().hex, assignment_id, original_name,
                            str(destination.relative_to(self.root)), size,
                            digest,
                        ),
                    )
        except Exception:
            shutil.rmtree(assignment_dir.parent, ignore_errors=True)
            raise
        return assignment_id

    def set_assignment_status(self, assignment_id: str, status: str) -> None:
        if status not in {"draft", "published"}:
            raise ValueError("Assignment status must be draft or published.")
        with self._db() as db:
            cursor = db.execute(
                "UPDATE assignments SET status = ? WHERE id = ?",
                (status, assignment_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Assignment not found.")

    def list_assignments(self, *, published_only: bool = False) -> list[dict]:
        query = "SELECT * FROM assignments"
        if published_only:
            query += " WHERE status = 'published'"
        query += " ORDER BY created_at DESC"
        with self._db() as db:
            rows = db.execute(query).fetchall()
        return [dict(row) for row in rows]

    def get_assignment(self, assignment_id: str) -> dict | None:
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM assignments WHERE id = ?", (assignment_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_assignment_files(self, assignment_id: str) -> list[dict]:
        with self._db() as db:
            rows = db.execute(
                """SELECT original_name, storage_path, size_bytes, sha256
                   FROM assignment_files
                   WHERE assignment_id = ? ORDER BY original_name""",
                (assignment_id,),
            ).fetchall()
        return [
            {**dict(row), "path": str(self.root / row["storage_path"])}
            for row in rows
        ]

    def submit(
        self,
        *,
        assignment_id: str,
        student_id: str,
        uploads,
    ) -> tuple[str, str]:
        student_id = student_id.strip()
        if not student_id or len(student_id) > 64 or any(
            character in student_id for character in "\r\n"
        ):
            raise ValueError("Enter a valid student identifier (1-64 characters).")
        assignment = self.get_assignment(assignment_id)
        if assignment is None or assignment["status"] != "published":
            raise ValueError("That assignment is not currently accepting work.")
        files = _file_paths(uploads)
        if not files:
            raise ValueError("Upload at least one artifact.")
        if len(files) > MAX_FILES_PER_SUBMISSION:
            raise ValueError("A maximum of 10 artifact files is allowed.")

        validated = []
        total_size = 0
        for path in files:
            if path.suffix.lower() not in FAMILY_EXTENSIONS[assignment["family"]]:
                allowed = ", ".join(sorted(FAMILY_EXTENSIONS[assignment["family"]]))
                raise ValueError(
                    f"{path.name} is not valid for {assignment['family']}. "
                    f"Accepted extensions: {allowed}"
                )
            metadata = self._metadata(path)
            total_size += metadata[1]
            validated.append((path, *metadata))
        if total_size > MAX_TOTAL_SUBMISSION_BYTES:
            raise ValueError("The combined submission size exceeds 100 MB.")

        if assignment["due_at"]:
            due = datetime.fromisoformat(
                assignment["due_at"].replace("Z", "+00:00")
            )
            if due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > due:
                raise ValueError("The assignment submission deadline has passed.")

        submission_id = uuid.uuid4().hex
        receipt_token = secrets.token_urlsafe(32)
        receipt_hash = hashlib.sha256(receipt_token.encode("utf-8")).hexdigest()
        submission_dir = (
            self.files_dir / "submissions" / assignment_id / submission_id
        )
        stored_files = []
        try:
            submission_dir.mkdir(parents=True, exist_ok=False)
            for source, original_name, size, digest in validated:
                stored_name = f"{uuid.uuid4().hex}{source.suffix.lower()}"
                destination = submission_dir / stored_name
                shutil.copyfile(source, destination)
                stored_files.append(
                    (destination, original_name, size, digest)
                )
            with self._db() as db:
                db.execute(
                    """INSERT INTO submissions
                    (id, assignment_id, student_id, receipt_hash, status,
                     submitted_at, updated_at)
                    VALUES (?, ?, ?, ?, 'submitted', ?, ?)""",
                    (
                        submission_id, assignment_id, student_id, receipt_hash,
                        _now(), _now(),
                    ),
                )
                for destination, original_name, size, digest in stored_files:
                    db.execute(
                        """INSERT INTO submission_files
                        (id, submission_id, original_name, storage_path,
                         size_bytes, sha256)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            uuid.uuid4().hex, submission_id, original_name,
                            str(destination.relative_to(self.root)), size,
                            digest,
                        ),
                    )
        except Exception:
            shutil.rmtree(submission_dir, ignore_errors=True)
            raise
        return submission_id, receipt_token

    def list_submissions(self, assignment_id: str | None = None) -> list[dict]:
        query = """
            SELECT s.id, s.assignment_id, a.title AS assignment_title,
                   a.family, s.student_id, s.status, s.teacher_score,
                   s.submitted_at, s.updated_at
            FROM submissions s JOIN assignments a ON a.id = s.assignment_id
        """
        params: tuple = ()
        if assignment_id:
            query += " WHERE s.assignment_id = ?"
            params = (assignment_id,)
        query += " ORDER BY s.submitted_at DESC"
        with self._db() as db:
            rows = db.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def get_submission(self, submission_id: str) -> dict | None:
        with self._db() as db:
            submission = db.execute(
                """SELECT s.*, a.title AS assignment_title, a.family,
                          a.rubric, a.instructions, a.grading_rubric_json,
                          a.automatic_grading, a.auto_release, a.openai_opt_in
                   FROM submissions s
                   JOIN assignments a ON a.id = s.assignment_id
                   WHERE s.id = ?""",
                (submission_id,),
            ).fetchone()
            if submission is None:
                return None
            result = dict(submission)
            rows = db.execute(
                """SELECT original_name, storage_path, size_bytes, sha256
                   FROM submission_files WHERE submission_id = ?
                   ORDER BY original_name""",
                (submission_id,),
            ).fetchall()
        result["files"] = [
            {**dict(row), "path": str(self.root / row["storage_path"])}
            for row in rows
        ]
        return result

    def review_submission(
        self,
        submission_id: str,
        *,
        score: float,
        feedback: str,
        integrity_notes: str = "",
        release: bool,
    ) -> None:
        if not 0 <= float(score) <= 100:
            raise ValueError("Score must be between 0 and 100.")
        feedback = feedback.strip()
        if release and not feedback:
            raise ValueError("Add instructor feedback before releasing it.")
        with self._db() as db:
            cursor = db.execute(
                """UPDATE submissions
                   SET status = ?, teacher_score = ?, teacher_feedback = ?,
                       integrity_notes = ?, feedback_is_automated = 0,
                       updated_at = ?
                   WHERE id = ?""",
                (
                    "released" if release else "reviewed", float(score),
                    feedback, integrity_notes.strip(), _now(), submission_id,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("Submission not found.")

    def save_automated_review(
        self,
        submission_id: str,
        *,
        score: float,
        feedback: str,
        release: bool,
    ) -> None:
        if not 0 <= float(score) <= 100:
            raise ValueError("Automated score must be between 0 and 100.")
        feedback = feedback.strip()
        if not feedback:
            raise ValueError("Automated feedback must not be empty.")
        with self._db() as db:
            cursor = db.execute(
                """UPDATE submissions
                   SET status = ?, teacher_score = ?, teacher_feedback = ?,
                       feedback_is_automated = 1, updated_at = ?
                   WHERE id = ? AND status = 'submitted'""",
                (
                    "released" if release else "reviewed", float(score),
                    feedback, _now(), submission_id,
                ),
            )
            if cursor.rowcount != 1:
                exists = db.execute(
                    "SELECT 1 FROM submissions WHERE id = ?", (submission_id,)
                ).fetchone()
                if exists is None:
                    raise ValueError("Submission not found.")
                raise ValueError(
                    "Submission was already reviewed; automated grading did "
                    "not overwrite the instructor's work."
                )

    def check_receipt(self, submission_id: str, receipt_token: str) -> dict | None:
        token_hash = hashlib.sha256(receipt_token.encode("utf-8")).hexdigest()
        with self._db() as db:
            row = db.execute(
                """SELECT s.id, s.status, s.teacher_score, s.teacher_feedback,
                          s.feedback_is_automated, s.submitted_at,
                          a.title AS assignment_title
                   FROM submissions s
                   JOIN assignments a ON a.id = s.assignment_id
                   WHERE s.id = ? AND s.receipt_hash = ?""",
                (submission_id, token_hash),
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        if result["status"] != "released":
            result["teacher_score"] = None
            result["teacher_feedback"] = ""
        return result

    def save_submission_analysis(
        self, submission_id: str, status: str, result_json: str
    ) -> None:
        if status not in {"ready_for_teacher_review", "needs_manual_review", "failed"}:
            raise ValueError(f"Unsupported analysis status: {status}")
        with self._db() as db:
            exists = db.execute(
                "SELECT 1 FROM submissions WHERE id = ?", (submission_id,)
            ).fetchone()
            if exists is None:
                raise ValueError("Submission not found.")
            db.execute(
                """INSERT INTO submission_analyses
                   (submission_id, status, result_json, updated_at)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(submission_id) DO UPDATE SET
                     status = excluded.status,
                     result_json = excluded.result_json,
                     updated_at = excluded.updated_at""",
                (submission_id, status, result_json, _now()),
            )

    def get_submission_analysis(self, submission_id: str) -> dict | None:
        with self._db() as db:
            row = db.execute(
                """SELECT status, result_json, updated_at
                   FROM submission_analyses WHERE submission_id = ?""",
                (submission_id,),
            ).fetchone()
        return dict(row) if row else None
