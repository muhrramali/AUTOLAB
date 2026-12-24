"""Student and instructor submission portals."""
from __future__ import annotations

import html
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gradio as gr
import pandas as pd

from autolab.data.portal_store import FAMILY_EXTENSIONS, PortalStore

FAMILIES = sorted(FAMILY_EXTENSIONS)
SESSION_COOKIE = "autolab_session"

_PORTAL_CSS = """
.gradio-container { max-width: 1180px !important; background: #f5f7fb; }
.gradio-container h1 { color: #172554; letter-spacing: -0.035em; }
.gradio-container button.primary {
  background: linear-gradient(110deg, #2563eb, #0891b2) !important;
  border: 0 !important;
}
.gradio-container .tab-nav button { font-weight: 600; }
"""

_AUTO_GRADE_EXECUTOR = ThreadPoolExecutor(
    max_workers=2, thread_name_prefix="autolab-grading"
)


def _assignment_choices(store: PortalStore, *, published_only: bool) -> list[tuple[str, str]]:
    assignments = store.list_assignments(published_only=published_only)
    return [
        (
            f"{item['title']} — {item['course']} ({item['family']})",
            item["id"],
        )
        for item in assignments
    ]


def _refresh_student_assignments(store: PortalStore):
    choices = _assignment_choices(store, published_only=True)
    selected = choices[0][1] if choices else None
    return (
        gr.update(
            choices=choices,
            value=selected,
        ),
        _assignment_info(store, selected),
    )


def _submission_choices(
    store: PortalStore, assignment_id: str | None = None
) -> list[tuple[str, str]]:
    submissions = store.list_submissions(assignment_id or None)
    return [
        (
            (
                f"{row['student_id']} — {row['assignment_title']} "
                f"({row['status']}; {row['submitted_at'][:16]})"
            ),
            row["id"],
        )
        for row in submissions
    ]


def _assignment_info(store: PortalStore, assignment_id: str | None) -> str:
    if not assignment_id:
        return "No published assignments are available yet."
    assignment = store.get_assignment(assignment_id)
    if assignment is None or assignment["status"] != "published":
        return "Select an available published assignment."
    due = assignment["due_at"] or "No deadline specified"
    instructions = html.escape(assignment["instructions"]).replace("\n", "  \n")
    extensions = ", ".join(sorted(FAMILY_EXTENSIONS[assignment["family"]]))
    grading_notice = ""
    if assignment.get("automatic_grading"):
        if assignment.get("openai_opt_in"):
            grading_notice = (
                "\n\n**Automated grading:** OpenAI API is selected. Extracted "
                "report text, rubric/instructions, and matching teacher "
                "reference excerpts are sent to OpenAI for grading when the "
                "API key is configured; otherwise no report is sent and "
                "instructor review is required."
            )
        else:
            grading_notice = (
                "\n\n**Automated grading:** Local Qwen is selected; report "
                "content stays on this server."
            )
        grading_notice += (
            " Feedback is automatically released only if the grading checks "
            "complete; otherwise it remains for instructor review."
            if assignment.get("auto_release")
            else " The instructor reviews the result before releasing feedback."
        )
    return (
        f"### {html.escape(assignment['title'])}\n"
        f"**Course/lab:** {html.escape(assignment['course'])}  \n"
        f"**Artifact family:** {assignment['family']}  \n"
        f"**Accepted file types:** `{html.escape(extensions)}`  \n"
        f"**Due:** {html.escape(due)}\n\n"
        f"{instructions}{grading_notice}"
    )


def _automated_feedback(result: dict) -> str:
    grade = result.get("rubric_grading", {})
    lines = [
        "Automated feedback generated from the instructor's weighted rubric.",
        "",
        f"Overall: {grade.get('summary', '').strip()}",
        "",
        "Criterion results:",
    ]
    for item in grade.get("criteria", []):
        lines.append(
            f"- {item['criterion']}: {item['awarded_points']:g}/"
            f"{item['max_points']:g}. {item['rationale']}"
        )
        if item.get("evidence"):
            lines.append(f"  Evidence: {item['evidence']}")
    for heading, key in (
        ("Strengths", "strengths"),
        ("Improvements", "improvements"),
        ("Items requiring review", "uncertainties"),
    ):
        values = grade.get(key, [])
        if values:
            lines.extend(["", f"{heading}:"])
            lines.extend(f"- {value}" for value in values)
    return "\n".join(lines).strip()


def _run_automatic_grading(store: PortalStore, submission_id: str) -> None:
    from autolab.services.submission_pipeline import run_submission_pipeline

    try:
        result = run_submission_pipeline(store, submission_id)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        store.save_submission_analysis(
            submission_id,
            "failed",
            json.dumps(
                {
                    "status": "failed",
                    "human_review_required": True,
                    "automatic_grading_error": str(exc),
                    "automated_score": None,
                    "auto_release": {
                        "eligible": False,
                        "released": False,
                        "reasons": ["Automated grading did not complete."],
                    },
                },
                ensure_ascii=False,
            ),
        )
        return

    score = result.get("automated_score")
    if score is None:
        return
    release = bool(result.get("auto_release", {}).get("eligible"))
    try:
        store.save_automated_review(
            submission_id,
            score=score,
            feedback=_automated_feedback(result),
            release=release,
        )
    except ValueError as exc:
        result["auto_release"]["eligible"] = False
        result["auto_release"]["released"] = False
        result["auto_release"]["reasons"].append(str(exc))
        result["human_review_required"] = True
    else:
        result["auto_release"]["released"] = release
        if not release:
            result["human_review_required"] = True
    store.save_submission_analysis(
        submission_id,
        result["status"],
        json.dumps(result, ensure_ascii=False),
    )


def _submit_student(
    store: PortalStore,
    assignment_id: str | None,
    uploads,
    request: gr.Request,
) -> str:
    if not assignment_id:
        return "Choose a published assignment first."
    session = store.get_auth_session(request.cookies.get(SESSION_COOKIE))
    if session is None or session["role"] != "student":
        return "Your student session has expired. Sign in again."
    try:
        submission_id, receipt = store.submit(
            assignment_id=assignment_id,
            student_id=session["subject"],
            uploads=uploads,
        )
    except ValueError as exc:
        return f"**Submission not accepted:** {html.escape(str(exc))}"
    assignment = store.get_assignment(assignment_id)
    if assignment and assignment.get("automatic_grading"):
        _AUTO_GRADE_EXECUTOR.submit(
            _run_automatic_grading, store, submission_id
        )
        queue_status = (
            "**Automated grading is queued.** The score and feedback will "
            "appear here if the configured checks complete; otherwise the "
            "submission stays private for instructor review."
        )
    else:
        queue_status = "**Awaiting instructor review**"
    return (
        "## Submission received\n"
        f"- Receipt ID: `{submission_id}`\n"
        f"- Status: {queue_status}\n\n"
        "Save both values below to check for released feedback. The receipt "
        "token is shown only once.\n\n"
        f"**Receipt token:** `{receipt}`"
    )


def _check_student_receipt(
    store: PortalStore, submission_id: str, receipt_token: str
) -> str:
    result = store.check_receipt(
        (submission_id or "").strip(), (receipt_token or "").strip()
    )
    if result is None:
        return "Receipt not found. Check the ID and token and try again."
    if result["status"] != "released":
        return f"**{result['assignment_title']}** — feedback is not released yet."
    feedback = html.escape(result["teacher_feedback"]).replace("\n", "  \n")
    score_label = (
        "Automated score"
        if result.get("feedback_is_automated")
        else "Instructor score"
    )
    score = f"{result['teacher_score']:g}"
    automated_label = (
        "\n\n**Automated feedback:** This feedback was generated by the "
        "grading system. If you think it is incorrect, contact your "
        "instructor and include your receipt ID."
        if result.get("feedback_is_automated")
        else ""
    )
    return (
        f"## Feedback for {result['assignment_title']}\n"
        f"**{score_label}:** {score}/100\n\n"
        f"{feedback}{automated_label}"
    )


def build_student_portal(store: PortalStore | None = None) -> gr.Blocks:
    store = store or PortalStore()
    assignments = _assignment_choices(store, published_only=True)
    initial_assignment = assignments[0][1] if assignments else None

    def submit_authenticated(selected, files, request: gr.Request):
        return _submit_student(store, selected, files, request)

    with gr.Blocks(
        title="AutoLab Student Portal",
        theme=gr.themes.Soft(primary_hue="blue", secondary_hue="cyan"),
        css=_PORTAL_CSS,
    ) as portal:
        gr.Markdown(
            "# AutoLab\n"
            "### Student workspace\n"
            "Submit lab work securely, track your receipt, and view feedback "
            "when your instructor releases it.\n\n[Home / sign out](/)"
        )
        with gr.Tab("Submit work"):
            assignment = gr.Dropdown(
                choices=assignments,
                value=initial_assignment,
                label="Published assignment",
                interactive=True,
            )
            refresh = gr.Button("Refresh assignments")
            assignment_info = gr.Markdown(
                _assignment_info(store, initial_assignment)
            )
            refresh.click(
                lambda: _refresh_student_assignments(store),
                inputs=None,
                outputs=[assignment, assignment_info],
            )
            assignment.change(
                lambda selected: _assignment_info(store, selected),
                inputs=assignment,
                outputs=assignment_info,
            )
            uploads = gr.File(
                label=(
                    "Lab report/artifact files (up to 10 files, 25 MB each; "
                    "DOC reports accept PDF, DOCX, TXT, and MD)"
                ),
                file_count="multiple",
                type="filepath",
                file_types=sorted(
                    {extension for allowed in FAMILY_EXTENSIONS.values()
                     for extension in allowed}
                ),
            )
            submit = gr.Button("Submit work", variant="primary")
            receipt = gr.Markdown()
            submit.click(
                submit_authenticated,
                inputs=[assignment, uploads],
                outputs=receipt,
            )
            gr.Markdown(
                "Accepted file types are determined by the assignment family. "
                "Uploads stay in the local, Git-ignored `data/raw/portal/` "
                "directory. This portal does not execute submitted code. "
                "Analysis results are advisory; instructors review and release "
                "all scores and feedback."
            )
        with gr.Tab("Check feedback"):
            receipt_id = gr.Textbox(label="Receipt ID")
            receipt_token = gr.Textbox(
                label="Private receipt token", type="password"
            )
            check = gr.Button("Check released feedback")
            feedback = gr.Markdown()
            check.click(
                lambda submission_id, token: _check_student_receipt(
                    store, submission_id, token
                ),
                inputs=[receipt_id, receipt_token],
                outputs=feedback,
            )
    return portal


def _teacher_assignments(store: PortalStore):
    rows = store.list_assignments()
    table = [
        {
            "id": row["id"],
            "title": row["title"],
            "course": row["course"],
            "family": row["family"],
            "status": row["status"],
            "due_at": row["due_at"] or "",
            "automatic_grading": (
                "Enabled" if row["automatic_grading"] else "Off"
            ),
            "provider": (
                "OpenAI API"
                if row["openai_opt_in"]
                else "Local Qwen" if row["automatic_grading"] else "Not configured"
            ),
            "auto_release": "On" if row["auto_release"] else "Off",
        }
        for row in rows
    ]
    choices = [
        (f"{row['title']} — {row['course']} ({row['status']})", row["id"])
        for row in rows
    ]
    columns = [
        "id", "title", "course", "family", "status", "due_at",
        "automatic_grading", "provider", "auto_release",
    ]
    return pd.DataFrame(table, columns=columns), choices


def _assignment_dropdown_updates(store: PortalStore):
    _, choices = _teacher_assignments(store)
    return gr.update(
        choices=choices,
        value=choices[0][1] if choices else None,
    )


def _refresh_teacher_queue(store: PortalStore):
    _, assignments = _teacher_assignments(store)
    rows, submission_choices = _teacher_submission_table(store)
    return (
        gr.update(
            choices=[("All assignments", "")] + assignments,
            value="",
        ),
        rows,
        submission_choices,
    )


def _teacher_submission_table(
    store: PortalStore, assignment_id: str | None = None
):
    rows = store.list_submissions(assignment_id or None)
    choices = _submission_choices(store, assignment_id)

    def ai_risk_status(submission_id: str) -> str:
        analysis = store.get_submission_analysis(submission_id)
        if analysis is None:
            return "Not run"
        try:
            result = json.loads(analysis["result_json"])
        except json.JSONDecodeError:
            return "Analysis record unreadable"
        integrity = result.get("integrity", {})
        detection = integrity.get("result", {})
        return detection.get("verdict") or integrity.get("status", "Unavailable")

    table = [
        {
            "submission_id": row["id"],
            "assignment": row["assignment_title"],
            "family": row["family"],
            "student_id": row["student_id"],
            "status": row["status"],
            "score": row["teacher_score"],
            "AI-risk status": ai_risk_status(row["id"]),
            "submitted_at": row["submitted_at"],
        }
        for row in rows
    ]
    columns = [
        "submission_id", "assignment", "family", "student_id", "status",
        "score", "AI-risk status", "submitted_at",
    ]
    return (
        pd.DataFrame(table, columns=columns),
        gr.update(
            choices=choices,
            value=choices[0][1] if choices else None,
        ),
    )


def _submission_detail(store: PortalStore, submission_id: str | None):
    if not submission_id:
        return "Choose a submission.", [], None, "", "", "No analysis yet."
    row = store.get_submission(submission_id)
    if row is None:
        return "Submission not found.", [], None, "", "", "No analysis yet."
    files = [item["path"] for item in row["files"]]
    file_list = ", ".join(
        f"{html.escape(item['original_name'])} ({item['size_bytes']} bytes)"
        for item in row["files"]
    )
    rubric = html.escape(row["rubric"] or "No rubric provided.").replace(
        "\n", "  \n"
    )
    provider = (
        "OpenAI API"
        if row.get("openai_opt_in")
        else "Local Qwen" if row.get("automatic_grading") else "Not configured"
    )
    detail = (
        f"### {html.escape(row['assignment_title'])}\n"
        f"- Submission: `{html.escape(row['id'])}`\n"
        f"- Student identifier: `{html.escape(row['student_id'])}`\n"
        f"- Family: **{row['family']}**\n"
        f"- Submitted: {row['submitted_at']}\n"
        f"- Status: **{row['status']}**\n"
        f"- Files: {file_list}\n\n"
        f"- Automatic grading: **{'On' if row.get('automatic_grading') else 'Off'}**\n"
        f"- Grading provider: **{provider}**\n"
        f"- Automatic feedback release: **{'On' if row.get('auto_release') else 'Off'}**\n\n"
        f"**Assignment rubric**\n\n{rubric}\n\n"
        "Automated analysis is advisory. Confirm all findings against the "
        "original artifact before using them in assessment."
    )
    analysis = store.get_submission_analysis(submission_id)
    analysis_markdown = "No analysis has been run for this submission."
    if analysis:
        try:
            analysis_markdown = _analysis_markdown(
                json.loads(analysis["result_json"])
            )
        except json.JSONDecodeError:
            analysis_markdown = (
                "**Analysis record is unreadable.** Run analysis again or "
                "inspect the local application logs."
            )
    return (
        detail,
        files,
        row["teacher_score"],
        row["teacher_feedback"],
        row.get("integrity_notes", ""),
        analysis_markdown,
    )


def _assignment_reference_files(
    store: PortalStore, assignment_id: str | None
):
    if not assignment_id:
        return []
    return [
        item["path"] for item in store.get_assignment_files(assignment_id)
    ]


def _create_assignment(
    store: PortalStore,
    title,
    course,
    family,
    due_at,
    instructions,
    rubric,
    reference_files,
    publish,
    grading_rubric_json,
    automatic_grading,
    auto_release,
    openai_opt_in,
):
    try:
        assignment_id = store.create_assignment(
            title=title or "",
            course=course or "",
            family=family or "",
            due_at=due_at or "",
            instructions=instructions or "",
            rubric=rubric or "",
            reference_uploads=reference_files,
            published=bool(publish),
            grading_rubric_json=grading_rubric_json or "",
            automatic_grading=bool(automatic_grading),
            auto_release=bool(auto_release),
            openai_opt_in=bool(openai_opt_in),
        )
    except ValueError as exc:
        return (
            f"**Assignment not saved:** {html.escape(str(exc))}",
            _teacher_assignments(store)[0],
            _assignment_dropdown_updates(store),
        )
    return (
        (
            f"Assignment `{assignment_id}` saved as "
            f"**{'published' if publish else 'draft'}**."
        ),
        _teacher_assignments(store)[0],
        _assignment_dropdown_updates(store),
    )


def _set_assignment_status(store: PortalStore, assignment_id, status):
    try:
        store.set_assignment_status(assignment_id or "", status or "")
    except ValueError as exc:
        return (
            f"**Could not update assignment:** {html.escape(str(exc))}",
            _teacher_assignments(store)[0],
            _assignment_dropdown_updates(store),
        )
    return (
        f"Assignment status set to **{status}**.",
        _teacher_assignments(store)[0],
        _assignment_dropdown_updates(store),
    )


def _save_teacher_review(
    store: PortalStore,
    submission_id,
    score,
    feedback,
    integrity_notes,
    release: bool,
):
    if not submission_id:
        return "Select a submission first."
    try:
        store.review_submission(
            submission_id,
            score=score,
            feedback=feedback or "",
            integrity_notes=integrity_notes or "",
            release=release,
        )
    except (TypeError, ValueError) as exc:
        return f"**Review not saved:** {html.escape(str(exc))}"
    if release:
        return "Feedback released to the student receipt portal."
    return "Review saved privately. It is not visible to the student."


def _save_review_and_refresh(
    store: PortalStore,
    submission_id,
    score,
    feedback,
    integrity_notes,
    release: bool,
    assignment_filter,
):
    status = _save_teacher_review(
        store, submission_id, score, feedback, integrity_notes, release
    )
    rows, choices = _teacher_submission_table(store, assignment_filter)
    return status, rows, choices


def _analysis_markdown(result: dict) -> str:
    def cell(value) -> str:
        return html.escape(str(value)).replace("|", "&#124;").replace("\n", " ")

    lines = [f"**Analysis status:** {cell(result['status'])}"]
    has_detail = False
    grade = result.get("rubric_grading", {})
    if grade.get("status") == "completed":
        has_detail = True
        lines.extend(
            [
                "",
                "## Automated rubric grade",
                f"**Score:** {cell(result.get('automated_score'))}/100  ",
                f"**Provider/model:** {cell(grade.get('provider'))} / "
                f"`{cell(grade.get('model'))}`  ",
                cell(grade["summary"]),
                "",
                "| Criterion | Points | Evidence | Rationale | Review flag |",
                "|---|---:|---|---|---|",
            ]
        )
        for item in grade["criteria"]:
            points = (
                f"{item['awarded_points']:g}/{item['max_points']:g}"
            )
            lines.append(
                f"| {cell(item['criterion'])} | {cell(points)} | "
                f"{cell(item['evidence'])} | {cell(item['rationale'])} | "
                f"{'Yes' if item['needs_review'] else 'No'} |"
            )
        auto_release = result.get("auto_release", {})
        lines.extend(
            [
                "",
                "**Automatic release:** "
                + (
                    "Released."
                    if auto_release.get("released")
                    else "Not released; instructor review is required."
                ),
            ]
        )
        for reason in auto_release.get("reasons", []):
            lines.append(f"- {cell(reason)}")
    elif grade.get("status") == "failed":
        has_detail = True
        lines.extend(
            [
                "",
                "## Automated rubric grade",
                f"**Not completed:** {cell(grade.get('reason', 'Unknown error'))}",
            ]
        )

    integrity = result.get("integrity", {})
    if integrity.get("status") not in {None, "not_run"}:
        has_detail = True
        lines.extend(["", "## AI-writing risk (separate from grade)"])
        if integrity.get("result"):
            detection = integrity["result"]
            lines.append(f"**Status:** {cell(integrity['status'])}  ")
            lines.append(f"**Signal:** {cell(detection.get('verdict'))}")
            scores = detection.get("scores", {})
            if scores:
                lines.append(
                    "**Raw model signals (not percentages):** "
                    + cell(json.dumps(scores, ensure_ascii=False))
                )
            lines.append(
                "This is an advisory detector signal, not proof or a literal "
                "percentage of AI-written content; it never changes the grade."
            )
            for warning in detection.get("warnings", []):
                lines.append(f"- {cell(warning)}")
        else:
            lines.append(
                f"**Status:** {cell(integrity.get('status'))} — "
                f"{cell(integrity.get('reason', 'No conclusion available.'))}"
            )

    review = result.get("local_qwen_review", {})
    if review.get("status") == "completed":
        has_detail = True
        lines.extend(
            [
                "",
                "## Local Qwen rubric review (advisory)",
                f"**Provider/model:** {cell(review['provider'])} / "
                f"`{cell(review['model'])}`  ",
                "**Final score:** Not awarded by this advisory review.",
                "",
                cell(review["summary"]),
                "",
                "| Rubric criterion | Suggested level | Evidence | Rationale |",
                "|---|---:|---|---|",
            ]
        )
        for item in review["criteria"]:
            level = item["suggested_level"]
            lines.append(
                f"| {cell(item['criterion'])} | "
                f"{cell(level if level is not None else 'Not suggested')} | "
                f"{cell(item['evidence'])} | {cell(item['rationale'])} |"
            )
        for title, key in (
            ("Strengths", "strengths"),
            ("Areas to review", "improvements"),
            ("Uncertainties", "uncertainties"),
        ):
            values = review[key]
            if values:
                lines.extend(["", f"### {title}"])
                lines.extend(f"- {cell(value)}" for value in values)

    citations = result.get("retrieval", {}).get("citations", [])
    if citations:
        has_detail = True
        lines.extend(["", "### Retrieved teacher references (BM25)"])
        lines.extend(
            f"- **{cell(item['source'])}**, chunk {cell(item['chunk'])}: "
            f"{cell(item['text'])}"
            for item in citations
        )
    if result.get("artifacts"):
        has_detail = True
        lines.extend(["", "### File extraction"])
        for artifact in result["artifacts"]:
            status = cell(artifact["extraction_status"])
            note = cell(artifact["extraction_note"]) if artifact["extraction_note"] else ""
            lines.append(
                f"- **{cell(artifact['name'])}:** {status}"
                + (f" — {note}" if note else "")
            )
    if not has_detail:
        lines.extend(
            [
                "",
                f"```json\n{json.dumps(result, indent=2, ensure_ascii=False)}\n```",
            ]
        )
    return "\n".join(lines)


def _run_submission_analysis(
    store: PortalStore,
    submission_id: str | None,
    use_local_qwen: bool = False,
):
    if not submission_id:
        return "Select a submission first."
    from autolab.services.local_qwen import LocalAnalysisError
    from autolab.services.submission_pipeline import run_submission_pipeline

    try:
        result = run_submission_pipeline(
            store, submission_id, use_local_qwen=use_local_qwen
        )
    except (OSError, ImportError, ValueError, LocalAnalysisError) as exc:
        return f"**Analysis failed:** {html.escape(str(exc))}"
    return _analysis_markdown(result)


def _import_roster(store: PortalStore, roster_file):
    if not roster_file:
        return "Select a CSV roster first.", pd.DataFrame(
            columns=["student_id", "name", "activation_code"]
        )
    path = roster_file if isinstance(roster_file, (str, Path)) else roster_file.name
    try:
        accounts = store.import_student_roster(path)
    except (OSError, UnicodeError, ValueError) as exc:
        return f"**Roster not imported:** {html.escape(str(exc))}", pd.DataFrame(
            columns=["student_id", "name", "activation_code"]
        )
    table = pd.DataFrame(accounts, columns=[
        "student_id", "name", "activation_code"
    ])
    return (
        (
            f"Created {len(accounts)} accounts. Activation codes are shown once; "
            "give each code privately to its student. Students activate at `/activate`."
        ),
        table,
    )


def build_teacher_portal(store: PortalStore | None = None) -> gr.Blocks:
    store = store or PortalStore()
    assignment_rows, assignment_choices = _teacher_assignments(store)
    submission_rows, submission_choices = _teacher_submission_table(store)

    with gr.Blocks(
        title="AutoLab Teacher Portal",
        theme=gr.themes.Soft(primary_hue="blue", secondary_hue="cyan"),
        css=_PORTAL_CSS,
    ) as portal:
        gr.Markdown(
            "# AutoLab\n"
            "### Teacher workspace\n"
            "Manage the roster and assignments, review submissions, and "
            "control when feedback becomes visible.\n\n[Home / sign out](/)"
        )
        with gr.Tab("Student accounts"):
            gr.Markdown(
                "Import a UTF-8 CSV with `student_id,name,email` columns. "
                "Passwords are never included in the roster. Each activation "
                "code is shown once and expires after seven days."
            )
            roster_file = gr.File(
                label="Student roster CSV", file_count="single", type="filepath"
            )
            import_roster = gr.Button("Create student accounts", variant="primary")
            roster_status = gr.Markdown()
            activation_codes = gr.Dataframe(
                headers=["student_id", "name", "activation_code"],
                label="One-time activation codes — distribute privately",
                interactive=False,
            )
            import_roster.click(
                lambda file: _import_roster(store, file),
                inputs=roster_file,
                outputs=[roster_status, activation_codes],
            )
        with gr.Tab("Assignments"):
            gr.Markdown(
                "Teacher reference files are private and are never shown in "
                "the student portal."
            )
            title = gr.Textbox(label="Assignment title")
            course = gr.Textbox(label="Course/lab")
            family = gr.Dropdown(
                choices=FAMILIES, value=FAMILIES[0], label="Artifact family"
            )
            due_at = gr.Textbox(
                label="Due date/time (optional ISO format)",
                placeholder="2027-01-15T23:59:00+05:00",
            )
            instructions = gr.Textbox(
                label="Student-facing instructions", lines=6
            )
            rubric = gr.Textbox(label="Instructor rubric", lines=5)
            gr.Markdown(
                "For automatic DOC grading, enter JSON criteria with a "
                "`criterion`, `max_points`, and `description` for each item. "
                "The maximum points must total exactly 100. Example:\n"
                "```json\n"
                '[{"criterion":"Results","max_points":40,'
                '"description":"Report measured values with units."},'
                '{"criterion":"Analysis","max_points":60,'
                '"description":"Explain results using theory and evidence."}]'
                "\n```"
            )
            grading_rubric_json = gr.Textbox(
                label="Weighted grading criteria (JSON; required for automatic grading)",
                lines=8,
                placeholder=(
                    '[{"criterion":"Results","max_points":40,'
                    '"description":"Report measured results with units and compare '
                    'them to expected values."},{"criterion":"Analysis",'
                    '"max_points":60,"description":"Explain discrepancies using '
                    'relevant theory and evidence."}]'
                ),
            )
            automatic_grading = gr.Checkbox(
                label="Automatically grade DOC reports using the weighted rubric",
                value=False,
            )
            auto_release = gr.Checkbox(
                label=(
                    "Automatically release score and feedback when grading "
                    "checks pass"
                ),
                value=False,
            )
            openai_opt_in = gr.Checkbox(
                label=(
                    "Use OpenAI API for this assignment (I authorize sending "
                    "extracted reports, rubric/instructions, and matching "
                    "teacher references to OpenAI)"
                ),
                value=False,
            )
            reference_files = gr.File(
                label="Private teacher reference files",
                file_count="multiple",
                type="filepath",
            )
            publish = gr.Checkbox(
                label="Publish immediately to students", value=False
            )
            create = gr.Button("Save assignment", variant="primary")
            assignment_status = gr.Markdown()
            assignments_table = gr.Dataframe(
                value=assignment_rows,
                headers=list(assignment_rows.columns),
                label="Assignments",
                interactive=False,
            )
            assignment_select = gr.Dropdown(
                choices=assignment_choices, label="Assignment to manage"
            )
            status_select = gr.Dropdown(
                choices=["draft", "published"],
                value="published",
                label="Set assignment status",
            )
            set_status = gr.Button("Update assignment status")
            private_reference_files = gr.File(
                label="Private reference files for selected assignment",
                file_count="multiple",
                interactive=False,
            )
            create.click(
                lambda *values: _create_assignment(store, *values),
                inputs=[
                    title, course, family, due_at, instructions, rubric,
                    reference_files, publish, grading_rubric_json,
                    automatic_grading, auto_release, openai_opt_in,
                ],
                outputs=[
                    assignment_status, assignments_table, assignment_select,
                ],
            )
            set_status.click(
                lambda selected, state: _set_assignment_status(
                    store, selected, state
                ),
                inputs=[assignment_select, status_select],
                outputs=[
                    assignment_status, assignments_table, assignment_select,
                ],
            )
            assignment_select.change(
                lambda selected: _assignment_reference_files(store, selected),
                inputs=assignment_select,
                outputs=private_reference_files,
            )

        with gr.Tab("Submission review"):
            refresh = gr.Button("Refresh submissions")
            filter_assignment = gr.Dropdown(
                choices=[("All assignments", "")] + assignment_choices,
                value="",
                label="Filter by assignment",
            )
            submissions_table = gr.Dataframe(
                value=submission_rows,
                headers=list(submission_rows.columns),
                label="Submission queue",
                interactive=False,
            )
            submission_select = gr.Dropdown(
                choices=submission_choices,
                label="Submission to review",
            )
            detail = gr.Markdown()
            downloadable_files = gr.File(
                label="Download submitted artifact(s)",
                file_count="multiple",
                interactive=False,
            )
            score = gr.Number(
                label="Instructor score (0-100)", minimum=0, maximum=100
            )
            use_local_qwen = gr.Checkbox(
                label=(
                    "Use local Ollama/Qwen for DOC rubric review; use local "
                    "RapidOCR for scanned PDFs"
                ),
                value=False,
            )
            analyze_submission = gr.Button(
                "Run advisory analysis", variant="secondary"
            )
            analysis_output = gr.Markdown()
            student_feedback = gr.Textbox(
                label="Feedback for the student", lines=6
            )
            integrity_notes = gr.Textbox(
                label="Private instructor integrity-review notes",
                lines=3,
            )
            save_review = gr.Button("Save review (not released)")
            release_feedback = gr.Button(
                "Release score and feedback", variant="primary"
            )
            review_status = gr.Markdown()
            refresh.click(
                lambda: _refresh_teacher_queue(store),
                inputs=None,
                outputs=[
                    filter_assignment, submissions_table, submission_select,
                ],
            )
            filter_assignment.change(
                lambda selected: _teacher_submission_table(store, selected),
                inputs=filter_assignment,
                outputs=[submissions_table, submission_select],
            )
            submission_select.change(
                lambda selected: _submission_detail(store, selected),
                inputs=submission_select,
                outputs=[
                    detail, downloadable_files, score, student_feedback,
                    integrity_notes, analysis_output,
                ],
            )
            analyze_submission.click(
                lambda selected, use_qwen: _run_submission_analysis(
                    store, selected, use_local_qwen=use_qwen
                ),
                inputs=[submission_select, use_local_qwen],
                outputs=analysis_output,
            )
            save_review.click(
                lambda selected, points, comments, notes, assignment_filter_value:
                _save_review_and_refresh(
                    store, selected, points, comments, notes, False,
                    assignment_filter_value,
                ),
                inputs=[
                    submission_select, score, student_feedback, integrity_notes,
                    filter_assignment,
                ],
                outputs=[review_status, submissions_table, submission_select],
            )
            release_feedback.click(
                lambda selected, points, comments, notes, assignment_filter_value:
                _save_review_and_refresh(
                    store, selected, points, comments, notes, True,
                    assignment_filter_value,
                ),
                inputs=[
                    submission_select, score, student_feedback, integrity_notes,
                    filter_assignment,
                ],
                outputs=[review_status, submissions_table, submission_select],
            )
            gr.Markdown(
                "Submitted code is stored without execution. AutoLab's current "
                "automated analysis is advisory only. Integrity signals must "
                "never trigger an automatic penalty."
            )
    return portal

