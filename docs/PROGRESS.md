# AutoLab progress

## Step 0 — clean the old project

Done. The old Python application was removed from the working tree on 24 December 2026.

Git commit `58c6906` on branch `backup/old-structure` keeps the old code. The working branch is still `master`.

Copied outside the workspace, because Git ignores them:

- `D:\7TH SEM\FYP\AUTOLAB-backup-ignored\.env`
- `D:\7TH SEM\FYP\AUTOLAB-backup-ignored\data\raw\portal\`

Removed:

- `autolab/`, `tests/`, `scripts/`, `notebooks/`, `dist/`, `results/`
- `README.md`, `requirements.txt`, `pyproject.toml`, `Makefile`
- `.pytest_cache/`, `.ruff_cache/`

Kept:

- `.git`, `.env`, `.env.example`, `.gitignore`, `.vscode`, `.venv`
- `data/` (datasets, lab files, portal database)
- `docs/` (research writing and prompts)
- `models/` (empty placeholder)

## Current implementation

The rebuilt application now includes:

- FastAPI authentication, lab, submission, report, review, and knowledge APIs.
- SQLite persistence and demo data seeding.
- Mock, local, and opt-in external provider adapters.
- Static artifact extraction including PDF and DOCX reports, retrieval, diagnosis, grading, feedback, and integrity review.
- A React/Vite frontend for sign-in, workflow dashboard, multimodal upload, reports, grading, feedback release, integrity review, and course-material ingestion.
- Packaging, Makefile commands, Dockerfiles, and docker-compose configuration.
- Automated backend tests.

Validation:

- `15` backend tests pass.
- The API health endpoint returns `200`.
- The React production bundle builds successfully.
- The React app signs in against the API and loads seeded lab data.
- API health and frontend routes return `200` locally.
