"""Staged feedback. Students see one level at a time."""

from app.schemas.contracts import ArtifactRepresentation, Diagnosis, Evidence, Feedback

LEVELS = ("hint", "explanation", "solution")


def make_feedback(diagnoses: list[Diagnosis], knowledge: list[Evidence], demo: bool) -> Feedback:
    """Write all three stages. The caller stores them and releases only the hint at first."""
    source = knowledge[0].source if knowledge else "the lab notes"
    page = knowledge[0].page_or_region if knowledge else ""
    where = f"{source} {page}".strip()
    if diagnoses:
        hint = f"Look again at {where}. Which part of your file disagrees with that note?"
        explanation = diagnoses[0].root_cause
        solution = diagnoses[0].correction
    else:
        hint = f"Check your file against {where} before you treat this as the final version."
        explanation = "No fault was listed in the reading, so there is no error to explain."
        solution = "Keep the submitted file as it is, unless your instructor asks for a change."
    if demo:
        hint = f"DEMO DATA. {hint}"
        explanation = f"DEMO DATA. {explanation}"
        solution = f"DEMO DATA. {solution}"
    return Feedback(hint=hint, explanation=explanation, solution=solution, released_level="hint")


def draft_feedback_with_local_model(
    provider,
    diagnoses: list[Diagnosis],
    submission_evidence: list[Evidence],
    knowledge: list[Evidence],
    representations: list[ArtifactRepresentation],
    demo: bool,
) -> Feedback:
    """Create short, evidence-grounded feedback for instructor review."""
    evidence_by_id = {item.id: item for item in submission_evidence + knowledge}
    findings = []
    for item in diagnoses[:8]:
        findings.append(
            {
                "error_type": item.error_type[:128],
                "location": item.location[:255],
                "root_cause": item.root_cause[:600],
                "correction": item.correction[:600],
                "evidence": [
                    {
                        "source": evidence_by_id[evidence_id].source[:255],
                        "page_or_region": evidence_by_id[evidence_id].page_or_region[:64],
                        "excerpt": evidence_by_id[evidence_id].excerpt[:500],
                    }
                    for evidence_id in item.evidence_ids
                    if evidence_id in evidence_by_id
                ][:4],
            }
        )

    text_budget = max(1, 6_000 // max(1, min(len(representations), 8)))
    artifact_readings = [
        {
            "type": item.type[:64],
            "readable_text": item.ocr_text[:text_budget],
            "observed_errors": item.error_messages[:10],
        }
        for item in representations[:8]
    ]
    retrieved_notes = [
        {
            "source": item.source[:255],
            "page_or_region": item.page_or_region[:64],
            "excerpt": item.excerpt[:500],
        }
        for item in knowledge[:6]
    ]
    result = provider.complete_json(
        "draft_feedback",
        {
            "findings": findings,
            "artifact_readings": artifact_readings,
            "course_evidence": retrieved_notes,
        },
    )
    values = {}
    for key in ("hint", "explanation", "solution"):
        value = result.get(key)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 1200:
            raise ValueError(f"The local model returned invalid {key} feedback.")
        values[key] = value.strip()
    if demo:
        values = {key: f"DEMO DATA. {value}" for key, value in values.items()}
    return Feedback(**values, released_level="hint")


def visible_feedback(feedback: Feedback, released_level: str) -> dict:
    """Hide stages the instructor has not released."""
    level = released_level if released_level in LEVELS else "hint"
    rank = LEVELS.index(level)
    return {
        "released_level": level,
        "hint": feedback.hint,
        "explanation": feedback.explanation if rank >= 1 else "",
        "solution": feedback.solution if rank >= 2 else "",
    }
