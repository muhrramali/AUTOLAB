# AutoLab

AutoLab is a locally-first lab-submission assessment platform. It combines
FastAPI, SQLite, vision/provider adapters, retrieval, grading, staged feedback,
and integrity review without executing submitted student code.

## Quick start

Windows PowerShell:

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m pip install -e .
npm --prefix frontend install
```

Use Node.js 22.12 or newer for the Vite frontend.

Start the API:

```powershell
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Start the React frontend in a second terminal:

```powershell
npm --prefix frontend run dev
```

Open `http://localhost:5173`.

The frontend uses `VITE_API_BASE` to find the API. It defaults to
`http://127.0.0.1:8000`; set it in `frontend/.env.local` when the API is hosted
elsewhere. The API allows the Vite development origin by default.

The seeded **CS-401 Control Systems** lab uses family **F3 — Waveforms and
measurements**. Submit response plots, CSV measurements, MATLAB `.m` scripts,
and PDF/DOCX reports together. The lab also has a general starter note; upload
the instructor's actual manual from the instructor's Course Knowledge page
before relying on analysis or grading.

## Local vision model

Mock mode is the default and is not real analysis. For local vision-language
artifact extraction and rubric proposals, install and start Ollama. Pull the
compact Apache-licensed vision and text models with:

```bat
ollama pull moondream:1.8b
ollama pull qwen3:1.7b
```

Set these values in the root `.env`, restart the API, and keep Ollama running:

```dotenv
AUTOLAB_PROVIDER=local
AUTOLAB_OLLAMA_BASE_URL=http://127.0.0.1:11434
AUTOLAB_LOCAL_VLM_MODEL=moondream:1.8b
AUTOLAB_LOCAL_GRADE_MODEL=qwen3:1.7b
```

The pipeline proposes provisional rubric marks automatically after upload.
Instructors can re-analyze all files or re-analyze a single artifact in the
submission report. AutoLab does not download model weights, and every proposed
mark still requires instructor review. Course knowledge files can be up to
200 MB each by default; configure `AUTOLAB_MAX_KNOWLEDGE_UPLOAD_MB` to change
that limit. The vision model reads submitted images; the text-only Qwen model
scores the structured report and rubric. Course PDFs must contain
selectable text; OCR scanned manuals before adding them to the knowledge base.

## OpenAI API provider (hosted)

AutoLab can use either the local Ollama provider or the hosted OpenAI API provider.
The provider is selected on the backend; the browser never receives the API key.
To enable OpenAI, create a key in the OpenAI Platform and put it only in the
root `.env` file (never commit that file):

```dotenv
AUTOLAB_PROVIDER=api
AUTOLAB_ALLOW_EXTERNAL_API=true
AUTOLAB_API_KEY=your-secret-api-key
AUTOLAB_API_BASE=https://api.openai.com/v1
AUTOLAB_API_MODEL=gpt-4.1-mini
```

Restart the backend after changing provider settings. To return to local Ollama,
set `AUTOLAB_PROVIDER=local`; to use the clearly labelled demo provider, set
`AUTOLAB_PROVIDER=mock`. The API provider uses the OpenAI Responses API for
structured JSON extraction, image inputs, rubric proposals, and staged feedback.
The existing instructor review gate remains in place: AI marks are provisional,
and an instructor must approve grades before release.

**Privacy and cost:** OpenAI API usage is billed separately from a ChatGPT
subscription. Enabling external processing can transmit submitted student work
and course materials to OpenAI. Obtain institutional approval and informed
consent, remove identifying information, and check applicable data-retention
requirements before enabling it. Keep `AUTOLAB_ALLOW_EXTERNAL_API=false`
unless external processing is explicitly approved. Never put the API key in
frontend environment variables or Git.

## Demo accounts

The database is seeded automatically on first API startup:

- Instructor: `instructor@autolab.local`
- Student: `student@autolab.local`
- Demo passwords default to `InstructorPass1` and `StudentPass123`; configure
  different values with `AUTOLAB_TEACHER_PASSWORD` and
  `AUTOLAB_STUDENT_PASSWORD` for local deployment.
- Set `AUTOLAB_JWT_SECRET` to a random secret of at least 32 bytes before use
  beyond a local demo.

## Privacy and safety

- Student code is read as static text and is never executed.
- PDF and DOCX lab reports are accepted; embedded text and DOCX tables are
  extracted for review. Scanned/image-only PDFs are marked for manual review.
- Mock mode uses clearly labelled demo results.
- External provider access remains disabled unless
  `AUTOLAB_ALLOW_EXTERNAL_API=1` and permission has been obtained.
- Integrity output is for human review only; it is not an accusation or verdict.

## Research datasets and detector evaluation

The research data layout, provenance schema, source catalog, and text-evaluation
commands are documented in [`data/benchmarks/README.md`](data/benchmarks/README.md).
It includes a held-out evaluation harness that compares supplied detector scores,
reports false-positive rates by language group, and writes an ROC graph. The
current repetition heuristic is only a weak baseline; no AI-authorship accuracy
is claimed until results are measured on licensed, labeled test data.

Public datasets are not downloaded automatically. Verify dataset and model
licenses separately, stream or sample large corpora, and keep public, synthetic,
and consented student results separate. Do not use the existing portal database
or uploads as research data without the required approvals and consent.

## Tests

```powershell
cd backend
..\\.venv\\Scripts\\python.exe -m pytest -q
```

Build the frontend with `npm --prefix frontend run build`.

To start the API and web app with Docker, run `docker compose up --build`.
The API is exposed at `http://localhost:8000` and the React app at
`http://localhost:5173`.
