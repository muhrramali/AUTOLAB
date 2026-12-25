"""Propose marks. The instructor still decides the final grade."""

import math

from app.core.config import get_settings
from app.db.models import Criterion
from app.schemas.contracts import ArtifactRepresentation, CriterionScore, Evidence


def propose_scores(
    criteria: list[Criterion],
    representations: list[ArtifactRepresentation],
    evidence: list[Evidence],
    demo: bool,
) -> list[CriterionScore]:
    """Create provisional marks; every mark still requires instructor review."""
    threshold = get_settings().review_confidence
    confidences = [item.confidence for item in representations] or [0.0]
    confidence = min(confidences)
    faults = [message for item in representations for message in item.error_messages]
    low_confidence = confidence < threshold
    needs_review = True
    excerpt = evidence[0].excerpt if evidence else "No course excerpt was retrieved."
    prefix = "DEMO DATA. " if demo else ""
    scores: list[CriterionScore] = []
    for criterion in criteria:
        if not representations:
            marks = 0.0
            reason = "No file was read, so this mark needs review."
        elif faults:
            marks = round(criterion.max_marks * 0.4, 2)
            reason = f"A fault was read in the file ({faults[0]}). Course note: {excerpt[:180]}"
        elif low_confidence:
            marks = round(criterion.max_marks * confidence, 2)
            reason = (
                f"The reading confidence is {confidence:.2f}, below the review line of {threshold:.2f}. "
                f"Course note: {excerpt[:180]}"
            )
        else:
            marks = float(criterion.max_marks)
            reason = (
                f"No explicit fault was extracted at confidence {confidence:.2f}; "
                "this is not a rubric verification. Instructor review is required. "
                f"Course note: {excerpt[:180]}"
            )
        scores.append(
            CriterionScore(
                criterion_id=criterion.id,
                marks=marks,
                max_marks=float(criterion.max_marks),
                reason=prefix + reason,
                confidence=confidence,
                needs_review=needs_review,
            )
        )
    return scores


def grade_with_local_model(
    provider,
    criteria: list[Criterion],
    representations: list[ArtifactRepresentation],
    evidence: list[Evidence],
    expected_solution: str,
) -> list[CriterionScore]:
    """Create validated, provisional rubric scores from local model evidence."""
    if not criteria:
        return []
    if not representations:
        return [
            CriterionScore(
                criterion_id=item.id,
                marks=0,
                max_marks=float(item.max_marks),
                reason="No artifacts were successfully analyzed; instructor review is required.",
                confidence=0,
                needs_review=True,
            )
            for item in criteria
        ]

    artifact_text_budget = max(1, 12_000 // len(representations))
    artifacts = []
    text_was_truncated = False
    for item in representations:
        readable_text = item.ocr_text[:artifact_text_budget]
        text_was_truncated = text_was_truncated or len(item.ocr_text) > len(readable_text)
        artifacts.append(
            {
                "artifact_id": item.artifact_id,
                "type": item.type,
                "components": [component.model_dump() for component in item.components[:50]],
                "connections": [connection.model_dump() for connection in item.connections[:50]],
                "values": item.values[:50],
                "error_messages": item.error_messages[:20],
                "readable_text": readable_text,
                "regions": [region.model_dump() for region in item.regions[:20]],
                "confidence": item.confidence,
            }
        )
    payload = {
        "expected_solution": expected_solution[:2_000],
        "criteria": [
            {
                "criterion_id": item.id,
                "name": item.name[:200],
                "description": item.description[:1_000],
                "max_marks": float(item.max_marks),
            }
            for item in criteria
        ],
        "artifacts": artifacts,
        "analysis_note": (
            "Some artifact text was truncated to fit the local model context; treat missing details as unknown."
            if text_was_truncated
            else ""
        ),
        "evidence": [
            {
                "kind": item.kind,
                "source": item.source[:255],
                "page_or_region": item.page_or_region[:64],
                "excerpt": item.excerpt[:800],
            }
            for item in evidence[:8]
        ],
    }
    raw = provider.complete_json("grade_submission", payload)
    raw_scores = raw.get("scores")
    if not isinstance(raw_scores, list):
        raise ValueError("The local model response did not contain a scores list.")

    criteria_by_id = {item.id: item for item in criteria}
    scores_by_id: dict[str, CriterionScore] = {}
    for item in raw_scores:
        if not isinstance(item, dict):
            raise ValueError("The local model returned a malformed rubric score.")
        criterion_id = item.get("criterion_id")
        criterion = criteria_by_id.get(criterion_id)
        if criterion is None:
            raise ValueError("The local model returned an unknown rubric criterion.")
        if criterion_id in scores_by_id:
            raise ValueError("The local model returned a duplicate rubric criterion.")

        marks = item.get("marks")
        confidence = item.get("confidence")
        reason = item.get("reason")
        if (
            isinstance(marks, bool)
            or not isinstance(marks, (int, float))
            or not math.isfinite(marks)
            or marks < 0
            or marks > criterion.max_marks
        ):
            raise ValueError(f"The local model returned invalid marks for {criterion.name}.")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise ValueError(f"The local model returned invalid confidence for {criterion.name}.")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"The local model did not explain its proposal for {criterion.name}.")

        scores_by_id[criterion_id] = CriterionScore(
            criterion_id=criterion_id,
            marks=float(marks),
            max_marks=float(criterion.max_marks),
            reason=reason.strip(),
            confidence=float(confidence),
            needs_review=True,
        )

    missing = [item.name for item in criteria if item.id not in scores_by_id]
    if missing:
        raise ValueError(f"The local model omitted rubric criteria: {', '.join(missing)}.")
    return [scores_by_id[item.id] for item in criteria]
