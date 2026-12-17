# AutoLab — Master Coding Prompt (for LLM Code Agents)

> **How to use:** Copy everything below the `===== PROMPT STARTS HERE =====` line and paste it into your code agent (Cursor, Claude Code, Devin, Copilot Workspace, Aider). If your agent has a small context window, feed it one BUILD PHASE at a time (Part A, §13) and always keep §14 (Output Rules) in every message. A one-paragraph short version is at the bottom for lightweight agents.

===== PROMPT STARTS HERE =====

# AUTOVAB → AutoLab: Full-System Build Specification

## 1. ROLE
You are a senior full-stack ML engineer and applied-NLP architect. You build production-grade, fully working code — complete files, no fragments, no stubs. You follow the build order in §13 exactly, and you never finish a phase without meeting its acceptance gate.

## 2. MISSION
Build **AutoLab**: a modular, locally-first web application that ingests university lab-submission artifacts (code, logs, schematics, network topologies, waveforms, SQL, reports, photos), structures them with a Vision-Language Model (VLM), diagnoses faults using Retrieval-Augmented Generation (RAG) over the official lab manuals, proposes rubric-based grades with evidence, generates staged feedback (hint → explanation → corrected solution), and runs an academic-integrity screen that **flags** AI-generated / copied content for human review — it never accuses.

The system must answer four research questions (build the evaluation harness in §11 for these):
- **RQ1** — Visual diagnosis accuracy of the VLM+RAG agent vs. baselines.
- **RQ2** — RAG vs. no-RAG (groundedness, hallucination rate).
- **RQ3** — Agreement of proposed grades with teacher gold grades.
- **RQ4** — Multimodal (text+code+image) vs. text-only integrity detection.

## 3. HARD CONSTRAINTS (never violate)
1. **Near-zero budget.** Default mode is fully offline: Ollama local models. A Gemini free-tier adapter exists but is opt-in only; no other external API is called.
2. **Six artifact families, all covered:** `CODE` (source, compile logs, test output), `NET` (topologies, device configs, CLI transcripts), `CIRC` (Logisim/Proteus/Multisim schematics, PCB layouts, truth tables, timing diagrams), `EMB` (firmware, pin maps, serial logs, breadboard/oscilloscope photos), `DATA` (SQL, ER diagrams, query results), `DOC` (lab reports, figures, viva sheets). Every pipeline stage must accept all six.
3. **Human-in-the-loop always.** Grades are *proposals* the teacher confirms; integrity results are *flags* with evidence, never verdicts like "plagiarized" or "AI-generated" — the only allowed status is `flag_for_review`.
4. **Evidence or silence.** Every diagnosis, grade, and feedback sentence must cite retrieved manual chunks or artifact extracts. Unsupported claims are dropped, not guessed.
5. **Graceful degradation.** If Ollama is down or a parser fails, the pipeline continues and marks that artifact `needs_manual_review`. Nothing crashes the whole submission.
6. **Privacy.** Everything stays on local disk (SQLite + files). Filenames are anonymized on ingest (UUIDs). Extracted text is truncated at 50,000 chars before entering any prompt (prompt-injection guard).

## 4. PINNED TECH STACK
- Python 3.11, type hints everywhere, docstrings on every public function.
- Backend: FastAPI + Uvicorn + Pydantic v2 + SQLAlchemy (SQLite) + multipart upload.
- UI: Gradio 4.x (single-file app, tabs per §10).
- VLM: Ollama serving `qwen3-vl:8b` (default) with an optional `gemini-1.5-flash` adapter; JSON enforced with Outlines or Pydantic-retry loop.
- RAG: `bge-m3` (dense) + `rank-bm25` (sparse) → FAISS (local index) → `Bge-reranker-v2-m3`; chunking 350–500 tokens, 15% overlap, heading-aware.
- Integrity: Dolos (code clone detection), MinHash, `fast-detect-gpt`, Binoculars (AI text), `imagehash` (figure reuse).
- Ops: Docker + docker-compose (services: `ollama`, `api`, `ui`), pytest, ruff, Makefile; W&B/MLflow optional logging behind a `settings.yaml` flag.
- Fine-tuning: Kaggle notebooks with Unsloth QLoRA on 2×T4 (§12) — notebooks only, never part of the app runtime.

## 5. REPOSITORY LAYOUT (create exactly this tree)
```text
autolab/
├── README.md  Makefile  docker-compose.yml  pyproject.toml  .env.example  .gitignore
├── config/
│   ├── settings.yaml            # endpoints, thresholds, hybrid weights, feedback policy
│   ├── fault_taxonomy.yaml      # seed taxonomy from §7 (agent extends to ≥30)
│   └── rubrics/                 # one YAML per lab exercise (format in §6.4)
├── app/                         # FastAPI backend
│   ├── main.py                  # app factory, health check, router registration
│   ├── db.py                    # SQLAlchemy engine, session, create_all
│   ├── models/                  # Pydantic v2 schemas (§6) + ORM tables
│   ├── api/                     # routers: submissions, structure, diagnosis,
│   │                            # grading, feedback, integrity, rag, eval
│   └── services/pipeline.py     # orchestrates ingest→structure→diagnose→grade
├── ml/
│   ├── ingestion/               # registry.py + code_ingest.py net_ingest.py
│   │                            # circ_ingest.py emb_ingest.py data_ingest.py doc_ingest.py
│   ├── structuring/             # vlm_client.py (Ollama/Gemini adapter), prompts/*.md,
│   │                            # validators.py (Pydantic + 3-try repair loop)
│   ├── rag/                     # chunker.py embedder.py bm25.py index.py
│   │                            # reranker.py retriever.py ingest_manual.py
│   ├── diagnosis/               # engine.py evidence.py
│   ├── grading/                 # rubric_engine.py agreement.py (Cohen's kappa)
│   ├── feedback/                # staged.py (hint/explanation/solution + gating)
│   └── integrity/               # text_detectors.py code_detectors.py
│                                # image_detectors.py attribution.py fuse.py
├── ui/gradio_app.py             # tabs per §10
├── data/
│   ├── manuals/<course>/        # RAG corpus (PDF/DOCX + extracted .md)
│   ├── submissions/             # runtime uploads (anonymized UUID tree)
│   ├── benchmark/               # annotated gold set (format in §11.4)
│   └── fixtures/                # tiny per-family test files for pytest
├── eval/                        # rq1_diagnosis.py rq2_rag_ablation.py
│                                # rq3_grading.py rq4_integrity.py latency.py
│                                # annotation_agreement.py report_generator.py
├── notebooks/                   # 01_finetune_qwen3vl.ipynb 02_export_ollama.ipynb
├── infra/                       # Dockerfile.api Dockerfile.ui ollama/Modelfile
└── tests/                       # test_ingest.py test_structuring.py test_rag.py
                                 # test_diagnosis.py test_grading.py test_integrity.py
                                 # test_api.py conftest.py
```

## 6. CORE DATA CONTRACTS (implement verbatim; Pydantic v2)
```python
Family = Literal["CODE", "NET", "CIRC", "EMB", "DATA", "DOC"]

class Artifact(BaseModel):
    id: str; submission_id: str; family: Family
    file_type: str                      # e.g. "circ_logisim", "code_cpp", "log_serial"
    raw_path: str; sha256: str
    extracted: dict | None = None       # parser output: text, tables, code AST summary
    status: Literal["pending","structured","needs_manual_review"] = "pending"

class Diagnosis(BaseModel):
    fault_id: str                       # e.g. "F-CIRC-02"
    family: Family; artifact_id: str
    symptom: str                        # what is observed in the artifact
    root_cause: str                     # why it is wrong, grounded in manual
    evidence: list[Evidence]            # {quote, source: "manual#Lab03 §2.1" | "artifact:<id>", span}
    confidence: float                   # 0..1, from VLM + reranker scores
    corrected: str                      # what the correct version looks like

class Grade(BaseModel):
    criterion_id: str; score: float; max_score: float
    evidence: list[Evidence]; comment: str
    teacher_override: float | None = None

class Feedback(BaseModel):
    stage: Literal["hint", "explanation", "solution"]
    text: str; references: list[str]
    released_by_policy: bool = True     # set by §8.6 gating rules

class IntegrityFlag(BaseModel):
    artifact_id: str; detector: str     # "dolos"|"fast-detect-gpt"|"binoculars"|"imagehash"|"minhash"
    score: float                        # raw detector score
    status: Literal["flag_for_review"] = "flag_for_review"   # only allowed value
    matched_sources: list[MatchedSource]  # {source: "peer:<submission_id>"|"web:<url>", similarity, fragments}
    reviewer_decision: Literal["pending","confirmed_issue","dismissed"] = "pending"
    reviewer_note: str = ""
```
Rubric YAML (one file per lab exercise):
```yaml
lab: "CSE-211L Digital Logic — Lab 03"
families: [CIRC]
criteria:
  - {id: C1, description: "Circuit matches manual Figure 2 topology", weight: 0.30, evidence_required: true}
  - {id: C2, description: "Truth table complete and consistent",    weight: 0.30, evidence_required: true}
  - {id: C3, description: "Timing analysis correct",                 weight: 0.20, evidence_required: true}
  - {id: C4, description: "Report answers all questions",            weight: 0.20, evidence_required: false}
```

## 7. SEED FAULT TAXONOMY (write into config/fault_taxonomy.yaml; keep ≥30 entries)
```yaml
CODE: [compile/syntax error, off-by-one loop bound, wrong branch condition, uninitialized variable,
       type mismatch, wrong data structure / complexity, resource leak, test failure vs spec]
NET:  [wrong subnet mask, IP conflict, missing default route, wrong VLAN, ACL blocks required traffic,
       topology mismatch with required diagram]
CIRC: [wrong gate/component value, floating input, truth table ≠ circuit, timing/setup violation,
       missing clock, K-map simplification error, polarity reversal, missing pull-up/pull-down]
EMB:  [wrong baud rate, blocking delay, wrong pin mapping, missing debounce,
       sensor out-of-range in serial log, interrupt/watchdog misconfiguration]
DATA: [missing PK/FK constraint, wrong join type, ER diagram ≠ schema, wrong aggregate]
DOC:  [missing required section, claim unsupported by data/figures, text–table number inconsistency]
```
Each entry becomes `{fault_id: F-<FAM>-NN, name, detection_hint, typical_evidence}`.

## 8. MODULE SPECIFICATIONS

### 8.1 Ingestion & artifact registry (`ml/ingestion/`)
- `registry.py` routes each uploaded file to a family with a confidence score (extension + content sniffing: `.circ/.json`→CIRC, `.ino/.c` + Arduino headers→EMB, `.sql`→DATA, `.py/.java/.cpp`→CODE, `.pkt/.txt` with IOS-like commands→NET, `.docx/.pdf`→DOC). Borderline files get `family_confidence < 0.6` → `needs_manual_review`.
- Per-family ingestors extract raw material: code → plain text + AST summary; CIRC/EMB images → passed to VLM as-is; DOC → text + embedded figures listed as child artifacts; logs → line ranges of errors/warnings; topology files → node/edge lists when parseable.
- Every artifact is hashed (SHA-256), stored under `data/submissions/<uuid>/`, and recorded in SQLite.

### 8.2 VLM structuring (`ml/structuring/`)
- One prompt template per family in `ml/structuring/prompts/` (CODE.md, NET.md, CIRC.md, EMB.md, DATA.md, DOC.md). Each instructs the VLM to output JSON matching that family's Pydantic schema, list every visible element (gates, devices, SQL objects, report sections), and quote exact strings from the artifact.
- `vlm_client.py`: async adapter with `ollama` (default, `qwen3-vl:8b`, temperature 0.1) and `gemini` (opt-in) backends chosen by `settings.yaml`.
- `validators.py`: parse VLM output → Pydantic; on failure, send the validation error back to the VLM for repair (max 3 attempts); after 3 failures mark artifact `needs_manual_review` and continue.

### 8.3 Hybrid RAG (`ml/rag/`)
- `ingest_manual.py`: read `data/manuals/**`, split heading-aware into 350–500-token chunks (15% overlap), embed with `bge-m3`, build FAISS index + BM25 corpus; store `{course, lab, section, page}` metadata per chunk.
- `retriever.py`: dense FAISS top-20 + BM25 top-20 → merged score `0.6·dense + 0.4·bm25` (normalized) → rerank with `bge-reranker-v2-m3` → top-5 chunks returned with citations formatted `manual#<course>/<lab> §<section> p.<page>`.
- Every downstream module (diagnosis, grading, feedback, DOC integrity) must call the retriever and carry citations through to the UI.

### 8.4 Fault diagnosis (`ml/diagnosis/`)
- Input: structured artifact JSON + retrieved manual chunks + the fault taxonomy filtered to the artifact's family.
- Two-step prompt: (1) *symptom extraction* — list every deviation between artifact and manual expectations; (2) *root-cause mapping* — map each symptom to one or more `fault_id`s with evidence quotes. Require the model to output `confidence` and the `corrected` form.
- If no taxonomy entry fits, output `fault_id: "F-NEW"` with a free-text description (logged so the teacher can promote it into the taxonomy from the Settings tab).

### 8.5 Rubric grading (`ml/grading/`)
- For each rubric criterion: retrieve the top-3 manual chunks, compare against the structured artifact, output a `Grade` with score, evidence quotes, and a one-sentence comment. Never invent a criterion; never score without either evidence or `evidence_required: false`.
- `agreement.py`: Cohen's kappa + weighted kappa + per-criterion Pearson/Spearman vs. teacher grades (used by RQ3 and the Evals tab).

### 8.6 Staged feedback (`ml/feedback/`)
- Three stages per fault: **hint** (Socratic question pointing at the manual section, no answer), **explanation** (root cause + why the manual says otherwise), **solution** (corrected version with diff/rewritten snippet).
- Release policy in `settings.yaml` (per assignment, teacher-editable in UI): default `hint: always`, `explanation: on_second_request`, `solution: after_due_date`. `staged.py` enforces this; the student UI only renders stages whose `released_by_policy` is true.

### 8.7 Academic integrity (`ml/integrity/`) — FLAGS ONLY
- Text (DOC): `fast-detect-gpt` + `binoculars` → scores; MinHash n-gram overlap against the manual corpus and peer submissions.
- Code (CODE/EMB): Dolos similarity against peer submissions in the same cohort + public-clone heuristics; MinHash for near-duplicates.
- Figures (DOC/CIRC/EMB images): `imagehash` perceptual hash vs. peer figures and manual figures.
- `fuse.py` combines detector scores into a single `flag_for_review` record with all `matched_sources` and highlighted fragments. Output vocabulary is fixed: `flag_for_review` + reviewer decision fields. The words "plagiarism", "cheating", "AI-generated verdict" never appear in any output string.

## 9. FASTAPI SPECIFICATION (all under `/api`)
| Method | Path | Purpose |
|---|---|---|
| GET  | `/health` | 200 iff Ollama up, index loaded, detectors importable |
| POST | `/submissions` | multipart upload (many files) → `{submission_id, artifacts[]}` |
| GET  | `/submissions/{id}` | full state incl. per-artifact status |
| POST | `/submissions/{id}/run` | execute pipeline (idempotent; skips completed stages) |
| POST | `/submissions/{id}/diagnose` | list Diagnoses with evidence |
| POST | `/submissions/{id}/grade` | proposed Grades (teacher confirm endpoint: `PATCH`) |
| POST | `/submissions/{id}/feedback?stage=` | staged feedback honoring policy |
| POST | `/submissions/{id}/integrity` | run detectors → flags |
| PATCH| `/integrity/{flag_id}` | human review decision (confirmed_issue/dismissed + note) |
| POST | `/rag/ingest` | upload/replace a lab manual → reindex that course |
| POST | `/eval/run?rq=1..4` | run evaluation, return run id |
| GET  | `/eval/results` | JSON + rendered Markdown tables |
Add standard error envelope `{detail, stage, artifact_id}` and 503 with a clear message when Ollama is down.

## 10. GRADIO APP (`ui/gradio_app.py`) — tabs
1. **Dashboard** — submission queue with per-stage status chips; click → detail view.
2. **Upload & Structure** — multi-file upload; per-artifact card: family badge, confidence, extracted JSON in an editable JSON box (edits are logged as `teacher_correction`).
3. **Diagnosis** — fault cards: symptom, root cause, evidence quotes with expandable manual citations, confidence bar, `F-NEW` promotion button.
4. **Grading** — rubric table (criterion, proposed score, evidence, comment), teacher override column, export to PDF/CSV; header shows live kappa vs. overridden grades.
5. **Feedback** — three-stage reveal buttons respecting the policy; student preview toggle.
6. **Integrity** — flag list with detector scores, matched-source fragments highlighted, Confirm-issue / Dismiss buttons with reviewer note; prominent banner: "Flags are for human review — they are not verdicts."
7. **Evals** — run RQ1–RQ4, show metric tables and latency percentiles.
8. **Settings** — model endpoints, thresholds, feedback policy, taxonomy editor (promote F-NEW entries).
Launch with `gradio ui/gradio_app.py` on port 7860; it calls the FastAPI backend (default `http://localhost:8000`).

## 11. EVALUATION HARNESS (`eval/`)
1. **rq1_diagnosis.py** — fault-level precision/recall/F1 + root-cause exact-match accuracy for: AutoLab (VLM+RAG) vs. VLM-no-RAG vs. LLM-text-only (artifact text fed without images).
2. **rq2_rag_ablation.py** — with/without retrieval: groundedness (share of diagnosis claims traceable to a retrieved chunk), hallucination rate (claims with no supporting chunk), per-stage latency.
3. **rq3_grading.py** — Cohen's κ (weighted) and per-criterion correlations vs. teacher gold grades; report per-lab and pooled.
4. **rq4_integrity.py** — on the labeled benchmark: AUROC/F1 of `flag_for_review` correctness for the multimodal path vs. a text-only path (DOC text only, no code/image detectors).
5. **latency.py** — p50/p95 seconds per stage (ingest, structure, retrieve, diagnose, grade, integrity).
6. **annotation_agreement.py** — inter-annotator Cohen's κ between two labelers before gold is frozen (Label Studio CSV export → κ → report).
7. **Benchmark format** (`data/benchmark/samples/*.json`): `{submission_id, lab, families[], files[], gold: {diagnoses: [fault_ids], grades: {criterion: score}, provenance: {text: human|ai|copied, code: human|ai|copied, figures: human|ai|copied}}}`. Generate 10+ fixture samples per family in `data/fixtures/` so the test suite runs offline.
All scripts write JSON + Markdown to `eval/results/` and are re-rendered by the Evals tab.

## 12. FINE-TUNING TRACK (Kaggle notebooks, not app runtime)
- `01_finetune_qwen3vl.ipynb`: Unsloth QLoRA on `qwen3-vl-8b` (4-bit), LoRA r=16 α=32 targeting vision tower + q,k,v projections; training pairs = benchmark images/text → gold structured JSON; batch 1–2 with grad accumulation (2×T4), seq ≤2048, ≤3 epochs; log to W&B.
- `02_export_ollama.ipynb`: merge LoRA → GGUF → `infra/ollama/Modelfile` → `ollama create autolab-vlm` instructions.
Notebooks must state GPU-hour assumptions (≤30 hrs/week budget) and be runnable top-to-bottom.

## 13. BUILD ORDER — do phases in sequence; each gate must pass before the next
- **Phase 0 — Scaffold.** Repo tree from §5, `pyproject.toml`, Makefile (`setup/dev/test/lint/eval`), docker-compose, `.env.example`, settings.yaml, all Pydantic models + ORM tables, `pytest` skeleton. *Gate:* `make dev` starts API (8000) + UI (7860) + health 200 with Ollama stubbed.
- **Phase 1 — Ingestion.** registry + 6 ingestors + fixtures. *Gate:* upload one file per family via API; all six classified with extracted content; borderline → `needs_manual_review`.
- **Phase 2 — Structuring.** Ollama client, 6 family prompts, validator repair loop. *Gate:* every fixture returns schema-valid JSON or lands in manual review; test with Ollama mocked AND live.
- **Phase 3 — RAG.** chunker, embedder, BM25, FAISS, reranker, `/rag/ingest`. *Gate:* retrieval on a 2-manual corpus returns top-5 with citations; unit test for citation format.
- **Phase 4 — Diagnosis.** taxonomy load, two-step prompt, evidence extraction. *Gate:* on fixtures, ≥1 known fault found per family with evidence; F-NEW path works.
- **Phase 5 — Grading + feedback.** rubric engine, overrides, staged gating. *Gate:* rubric YAML → Grades with evidence; policy blocks unreleased stages; kappa function unit-tested.
- **Phase 6 — Integrity.** all detectors, fuse, review endpoints. *Gate:* flags produced for DOC/CODE/EMB fixtures; review PATCH works; forbidden-vocabulary test greps outputs for "plagiarism/cheating" and must find none.
- **Phase 7 — UI.** all 8 Gradio tabs wired to the API. *Gate:* full teacher walkthrough possible in the UI alone (upload → run → diagnose → grade → override → feedback → integrity review).
- **Phase 8 — Evaluation.** all §11 scripts + fixture benchmark. *Gate:* `make eval` produces RQ1–RQ4 tables + latency; runs offline.
- **Phase 9 — Training notebooks + Docker polish.** *Gate:* `docker compose up` brings the full stack healthy; notebooks documented with GPU-hour budget.

## 14. OUTPUT RULES (apply to every message you produce)
1. Write **complete files** — full imports, full functions, full tests. No `...`, no `# TODO`, no "left as exercise", no pseudocode.
2. Every file ≤400 lines; split rather than bloat. Type hints + docstrings on all public symbols.
3. After each phase, print a checklist against its acceptance gate and the exact commands to verify (`make ...`, `pytest ...`).
4. `ruff check` and `pytest` must pass before you claim a phase is done; if something cannot run in this environment, say so explicitly and provide the verification command.
5. Never fabricate library APIs — if unsure of a signature, use the canonical documented one and keep the call simple.
6. Keep all §3 hard constraints visible in code comments where they are enforced.

===== PROMPT ENDS HERE =====

---

## PART B — SHORT VERSION (for small-context agents)
> You are a senior full-stack ML engineer. Build **AutoLab**, a locally-first lab-assessment web app (FastAPI + Gradio + SQLite; VLM via Ollama `qwen3-vl:8b`; hybrid RAG with bge-m3 + BM25 + bge-reranker; integrity via Dolos, Fast-DetectGPT, Binoculars, imagehash). It ingests six artifact families (CODE, NET, CIRC, EMB, DATA, DOC), structures them into JSON with evidence quotes, diagnoses faults against lab manuals with citations, proposes rubric grades the teacher confirms, releases staged feedback (hint → explanation → solution) under a teacher policy, and raises integrity results only as `flag_for_review` with matched sources — never verdicts. Build in 10 phases (scaffold → ingestion → VLM structuring → RAG → diagnosis → grading/feedback → integrity → Gradio UI → offline evaluation harness for RQ1–RQ4 → Kaggle fine-tuning notebooks), with complete, tested code at every phase: no TODOs, no stubs, `pytest` and `ruff` green before each phase is called done. Offline by default, near-zero budget, human-in-the-loop everywhere.
