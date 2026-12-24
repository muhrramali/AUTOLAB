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

Phase 1 has not started. Waiting for `NEXT`.
