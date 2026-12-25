"""Create demo accounts, starter labs, and course notes when they are missing.

Run: python -m app.seed
"""

from pathlib import Path
from uuid import uuid4

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Criterion, Lab, Rubric, User
from app.db.session import SessionLocal, init_db
from app.modules.retrieval.ingest import replace_lab_chunks

INSTRUCTOR_EMAIL = "instructor@autolab.local"
STUDENT_EMAIL = "student@autolab.local"
STUDENT_PASSWORD = "StudentPass123"

BUILTIN_NOTES = {
    "CN-101": (
        "packet_tracer.md",
        """# Packet Tracer

# Addressing
A practice fault means the topology does not match the lab figure.
Give each PC an address in the required subnet and set the default gateway.
""",
    ),
    "DL-201": (
        "gates.md",
        """# Combinational logic

# Expected circuit
A practice fault means a gate or wire does not match the manual figure.
The voltage divider and the gate circuit must use the values in the expected solution.
""",
    ),
    "PR-301": (
        "compiler.md",
        """# Compiler output

# Reading a log
A practice fault means the program does not match the expected solution.
Read the compiler message and fix the listed line. Do not ignore a warning that the lab asks you to remove.
""",
    ),
    "CS-401": (
        "control_systems_lab.md",
        """# Control systems laboratory

General starter reference; replace with the instructor's actual lab manual before grading.

# Time response
Record the plant and controller transfer functions and identify the input signal.
Compare measured or simulated rise time, settling time, overshoot, and steady-state error
with the values and tolerance stated in the assigned lab manual.

# Stability
Use the method required by the assigned manual. Cite the plot, calculation, or measured
margin used to support each stability conclusion. Do not infer target values from this
general note.

# Evidence and reporting
Label axes and units on response plots. Include the controller settings, sampled data,
and enough working to reproduce calculations. Treat missing units or unreadable plots
as incomplete evidence, not as proof of an incorrect result.
""",
    ),
}

LABS = [
    {
        "code": "CN-101",
        "title": "Computer Networks — Packet Tracer addressing",
        "domain": "networks",
        "artifact_family": "F2",
        "verification_tier": "parse_and_vision",
        "expected_solution": "Each PC is in the required subnet and the default gateway matches the lab figure.",
        "criteria": [
            ("Topology", "Devices and links match the lab figure.", 5),
            ("Addressing", "Addresses and the gateway are correct.", 5),
        ],
    },
    {
        "code": "DL-201",
        "title": "Digital Logic — combinational circuit",
        "domain": "digital_logic",
        "artifact_family": "F2",
        "verification_tier": "vision",
        "expected_solution": "The gate circuit matches the manual figure, including the voltage divider values.",
        "criteria": [
            ("Circuit", "Gates and wires match the figure.", 6),
            ("Values", "Component values match the manual.", 4),
        ],
    },
    {
        "code": "PR-301",
        "title": "Programming — compiler log",
        "domain": "programming",
        "artifact_family": "F1",
        "verification_tier": "static_only",
        "expected_solution": "The program compiles and the output matches the lab sample. Student code is not executed here.",
        "criteria": [
            ("Correctness", "The reading matches the expected solution.", 10),
        ],
    },
    {
        "code": "CS-401",
        "title": "Control Systems — Time Response and Stability",
        "domain": "control_systems",
        "artifact_family": "F3",
        "verification_tier": "vision_and_numeric",
        "expected_solution": (
            "Compare transfer functions, response metrics, stability analysis, and plots "
            "with the assigned lab manual. Do not assume target values that are not provided."
        ),
        "criteria": [
            ("System model", "Transfer function and controller settings are stated and consistent.", 2.5),
            ("Time response", "Response metrics include units and are supported by plots or data.", 3),
            ("Stability", "Stability conclusion is supported by the assigned method and evidence.", 2.5),
            ("Report evidence", "Plots, calculations, and conclusions are traceable to the submission.", 2),
        ],
    },
]


def _add_lab(db, spec: dict) -> Lab:
    lab = Lab(
        id=str(uuid4()),
        code=spec["code"],
        title=spec["title"],
        domain=spec["domain"],
        artifact_family=spec["artifact_family"],
        verification_tier=spec["verification_tier"],
        expected_solution=spec["expected_solution"],
    )
    rubric = Rubric(id=str(uuid4()), lab_id=lab.id)
    db.add(lab)
    db.add(rubric)
    for position, (name, description, marks) in enumerate(spec["criteria"]):
        db.add(
            Criterion(
                id=str(uuid4()),
                rubric_id=rubric.id,
                name=name,
                description=description,
                max_marks=marks,
                position=position,
            )
        )
    return lab


def _notes_for_lab(code: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    root = get_settings().resolved_knowledge_dir()
    folder = {
        "CN-101": root / "networks",
        "DL-201": root / "digital_logic",
        "PR-301": root / "programming",
        "CS-401": root / "control_systems",
    }.get(code)
    if folder and folder.exists():
        for path in sorted(folder.glob("*.md")):
            text = path.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                found.append((path.name, text))
    if not found and code in BUILTIN_NOTES:
        found.append(BUILTIN_NOTES[code])
    return found


def seed_if_empty(db) -> bool:
    """Insert missing starter accounts and labs without overwriting existing rows."""
    settings = get_settings()
    instructor_password = settings.teacher_password or "InstructorPass1"
    seeded = False
    demo_accounts = [
        (INSTRUCTOR_EMAIL, "Demo Instructor", instructor_password, "instructor"),
        (STUDENT_EMAIL, "Demo Student", STUDENT_PASSWORD, "student"),
    ]
    for email, full_name, password, role in demo_accounts:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(
                User(
                    id=str(uuid4()),
                    email=email,
                    full_name=full_name,
                    password_hash=hash_password(password),
                    role=role,
                )
            )
            seeded = True

    existing_codes = {code for (code,) in db.query(Lab.code).all()}
    new_labs: list[Lab] = []
    for spec in LABS:
        if spec["code"] in existing_codes:
            continue
        lab = _add_lab(db, spec)
        new_labs.append(lab)
        seeded = True

    if new_labs:
        db.flush()
        for lab in new_labs:
            for source, text in _notes_for_lab(lab.code):
                replace_lab_chunks(db, lab.id, source, text)
    return seeded


def main() -> None:
    init_db()
    Path(get_settings().resolved_upload_dir()).mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        created = seed_if_empty(db)
        db.commit()
    finally:
        db.close()
    if created:
        print("Missing starter accounts, labs, or course notes were added.")
    else:
        print("Starter accounts, labs, and course notes are already present.")


if __name__ == "__main__":
    main()
