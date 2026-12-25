# AutoLab web application

AutoLab has a React/Vite frontend and a FastAPI backend:

- Frontend: `http://localhost:5173`
- API and interactive API docs: `http://127.0.0.1:8000` and `/docs`

Start the API from `backend/` with `python -m uvicorn app.main:app --reload`.
Start the frontend from `frontend/` with `npm run dev`. See the root
[`README.md`](../README.md) for setup and Docker instructions.

## Workflow

1. A student signs in and uploads one or more lab artifacts for an available
   lab. The API stores the upload and creates a submission record.
2. The pipeline reads supported text and images, builds a structured artifact
   representation, retrieves course-note chunks, and prepares diagnoses,
   rubric score proposals, staged feedback, and integrity-review flags.
3. The student report displays supported findings and staged feedback. Rubric
   marks remain hidden until an instructor approves and releases the grade;
   hints can remain available before that approval.
4. Instructors can inspect the full report, adjust proposed marks, review and
   edit AI-assisted feedback drafts, and approve the grade with a selected
   feedback release level. Reanalysis returns the grade to instructor review.
5. Instructors can add Markdown, text, PDF, or DOCX course materials from the
   Course Knowledge page. Files up to 200 MB are accepted by default; the
   limit is configurable with `AUTOLAB_MAX_KNOWLEDGE_UPLOAD_MB`.
6. Instructors can re-analyze the full submission or one artifact at a time.
   Existing instructor-entered rubric marks are retained when analysis runs
   again.

Student uploads accept PDF and DOCX lab reports alongside supported image and
text artifacts. Embedded PDF text and DOCX paragraphs/tables are extracted for
review (up to 50,000 characters per report); image-only or scanned PDFs are
marked for manual review rather than treated as successfully read.

Integrity output is advisory. It is not a verdict, does not change a grade,
and does not trigger a penalty. Submitted programs are read as text and are
never executed.

## Local modes and limitations

- The default provider is `mock`; its output is labeled `DEMO DATA` and must
  not be treated as model evaluation or actual grading.
- External-provider mode remains disabled unless explicitly enabled and
  configured. Obtain institutional approval before sending student material
  outside the local machine.
- OCR is optional and disabled by default. When enabled, the optional OCR
  packages and model weights must be available locally.
- Retrieval combines BM25 with a local hashing-vector similarity fallback.
  It does not download embeddings and is not a calibrated dense retrieval
  system.
- Local Moondream vision extraction and Qwen rubric scoring are available through Ollama
  when `AUTOLAB_PROVIDER=local` and the vision/grading model settings are
  configured. The recommended models are `moondream:1.8b` for vision and
  `qwen3:1.7b` for grading; AutoLab does not download weights.
  A missing service/model or malformed grading response is reported for
  instructor review rather than silently replaced with mock scores.
- Every score is a provisional proposal that requires instructor review; model
  output is not validated grading.
- In local mode, the grading model can draft evidence-grounded hint,
  explanation, and next-step feedback. If draft generation fails, the report
  shows the pipeline warning and retains deterministic feedback for review.
  Instructors remain responsible for the released grade and feedback.
- Integrity screening uses lightweight repetition, peer-overlap, and optional
  image-hash checks. Its scores are experimental and not calibrated.
- Course-specific accuracy claims require representative gold data and
  evaluation; mock results do not support such claims.

The API's public registration endpoint creates student accounts only.
Instructor accounts are seeded locally. Demo accounts are
`student@autolab.local` / `StudentPass123` and
`instructor@autolab.local` / `InstructorPass1` unless local configuration
overrides their passwords.
