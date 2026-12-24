# Student and teacher portals

The local server is available at `http://127.0.0.1:7860` by default. It serves
an AutoLab landing page and separate sign-in flows:

- `/login/student` — student sign-in.
- `/activate` — set a password using a one-time code issued from an imported
  roster.
- `/login/teacher` — teacher sign-in.
- `/student/` — published assignments, private student submissions, and
  released-feedback lookup.
- `/teacher/` — roster import, assignment management, submission review, and
  feedback release.
- `/research/` — the existing research tools (teacher role only).

Student roster CSV files must contain `student_id,name,email` columns.
Importing a roster creates inactive accounts and displays one-time activation
codes once; codes expire after seven days. Students create passwords of at
least 12 characters. Passwords are stored as PBKDF2-HMAC-SHA256 hashes.
Sessions use random opaque tokens, store only their hashes, and expire after
12 hours. The teacher username is `teacher`; set
`AUTOLAB_TEACHER_PASSWORD` in the ignored `.env` before launching.

The app remains bound to `127.0.0.1`. Campus access is not enabled until the
university provides HTTPS hosting. If HTTPS terminates at a trusted reverse
proxy, set `AUTOLAB_COOKIE_SECURE=1` and keep Uvicorn bound to loopback behind
that proxy. Do not expose this service over plain campus HTTP. Public Gradio
sharing remains disabled.

## Submission flow

The portals follow the thesis diagram's high-level sequence:

1. A signed-in student submits one or more files against a published
   assignment. The account ID is taken from the authenticated session, not a
   student-editable form field.
2. AutoLab records the assignment family, file names, sizes, and SHA-256
   checksums, and stores the artifacts privately.
3. For a DOC assignment, a teacher may configure automatic grading using
   structured JSON criteria. Each criterion has a unique name, description,
   and maximum points; the maximums must total exactly 100. The application
   validates the response and sums criterion points itself. A free-text rubric
   alone is not used to invent numeric weights.
4. When automatic grading is enabled, a submitted report is processed in the
   background. Local Qwen is the default provider. Teachers may separately
   enable automatic release; release is held if extraction is incomplete,
   model evidence cannot be verified, grading requests review, or mandatory
   AI-risk analysis fails. Otherwise, the generated score and feedback remain
   private for teacher review.
5. OpenAI is optional and requires an explicit per-assignment teacher opt-in.
   When selected, extracted report text, rubric/instructions, and matching
   BM25 teacher-reference excerpts are sent to OpenAI. Configure
   `OPENAI_API_KEY` (and optionally `AUTOLAB_OPENAI_MODEL`) in the ignored
   `.env`. Without a key, no report is sent and the submission requires manual
   review. Confirm institutional approval and student data-handling
   requirements before opting in.
6. AI-writing detection is run separately from grading. It never changes a
   grade or triggers a penalty. Without local threshold calibration, the
   teacher sees raw, uncalibrated detector signals; the system does not report
   a percentage of a report written by AI because these detectors cannot
   establish an exact fraction.
7. The teacher can verify model output against the original work, adjust the
   score and student-facing feedback, and release it manually. Students can
   retrieve released feedback only with their receipt ID and one-time receipt
   token. Automatically generated feedback is labeled and includes a contact-
   your-instructor route for corrections.

Instructor reference files and integrity-review notes are not exposed in the
student portal. Scores and feedback are not visible before release.

## Data handling and current limitations

- Portal records and uploads are stored under `data/raw/portal/`, which is
  Git-ignored. Student IDs and roster names/emails are stored locally for
  instructor review.
- Uploads are limited to 10 files per submission, 25 MB per file, and 100 MB
  total. ZIP files are not accepted or extracted.
- OCR runs locally in RapidOCR. Local grading sends extracted report text and
  rubric material only to the local `127.0.0.1:11434` service. OpenAI is never
  called unless the assignment explicitly selects it. OCR and model scores may
  be inaccurate, especially for handwriting, equations, or low-quality scans.
- Automated grade totals are deterministic sums of teacher-weighted points,
  but criterion evaluations are model-generated and require validation
  against actual course work before deployment. AI-writing detector output is
  a separate, advisory risk signal, not proof or a literal AI-use percentage.
  Detectors require local student-data calibration before any calibrated
  verdict is shown.
- CPU-only OCR and Qwen review can be slow on long scanned reports. The
  current real-file end-to-end smoke test covered one scanned page and the
  attached rubric; a complete 54-page scan has not been validated. In Colab,
  its GPU can accelerate Ollama/Qwen, but RapidOCR remains CPU-based.
- Submitted code is stored but **not executed**. The existing code grader is
  not an OS security sandbox.
- The default first-pass pipeline extracts supported text, runs deterministic
  DOC/CODE/EMB/NET/DATA checks where applicable, and retrieves matching
  teacher-reference chunks with BM25. In local Qwen mode, retrieved excerpts
  are passed separately from the assignment rubric as technical context; the
  review prompt keeps the rubric as the only source of scoring criteria and
  distinguishes report evidence from teacher references. Source and chunk
  labels are also retained in the teacher-facing retrieval citations. Retrieval
  is keyword-based BM25, not hybrid or embedding search. The optional local
  OCR/Qwen review mode remains advisory; configured automatic grading is a
  separate weighted-rubric workflow.
- Embedding-based hybrid retrieval and source-dataset ingestion are not yet
  integrated. Detector execution is integrated, but this project has no
  course-calibrated detector thresholds or labeled calibration dataset yet.
  Image-only artifacts may require manual review. The report's
  38-source list is not an import count; see
  [`DATA_SOURCE_AUDIT.md`](./DATA_SOURCE_AUDIT.md).
- Integrity results are always advisory and never trigger automatic penalties.
  Auto-released grades are supported only for explicitly configured weighted
  DOC rubrics; no course-specific accuracy claim is supported until manuals,
  rubrics, representative data, and evaluation have been supplied and tested.
