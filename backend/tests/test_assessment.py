import pytest

from app.db.models import Criterion
from app.modules.assessment.grade import grade_with_local_model
from app.schemas.contracts import ArtifactRepresentation, Evidence


class GradingProvider:
    def __init__(self, scores):
        self.scores = scores
        self.task = None
        self.payload = None

    def complete_json(self, task, payload):
        self.task = task
        self.payload = payload
        return {"scores": self.scores}


def _criterion():
    return Criterion(
        id="criterion-1",
        rubric_id="rubric-1",
        name="Time response",
        description="Report settling time with units and evidence.",
        max_marks=10,
        position=0,
    )


def test_local_grading_is_rubric_bound_and_always_provisional():
    provider = GradingProvider(
        [{"criterion_id": "criterion-1", "marks": 7, "reason": "report.pdf: settling time 2.1 s", "confidence": 0.8}]
    )
    scores = grade_with_local_model(
        provider,
        [_criterion()],
        [
            ArtifactRepresentation(
                artifact_id="artifact-1",
                type="report",
                domain="control_systems",
                ocr_text="Settling time: 2.1 s.",
                confidence=0.9,
            )
        ],
        [Evidence(id="evidence-1", kind="submission", source="report.pdf", page_or_region="Page 1", excerpt="Settling time: 2.1 s.")],
        "Compare metrics with the assigned lab manual.",
    )

    assert provider.task == "grade_submission"
    assert provider.payload["criteria"][0]["criterion_id"] == "criterion-1"
    assert scores[0].marks == 7
    assert scores[0].needs_review is True


def test_local_grading_rejects_marks_outside_rubric():
    provider = GradingProvider(
        [{"criterion_id": "criterion-1", "marks": 11, "reason": "Unsupported score.", "confidence": 0.8}]
    )
    representation = ArtifactRepresentation(
        artifact_id="artifact-1",
        type="report",
        domain="control_systems",
        ocr_text="Report text.",
        confidence=0.8,
    )
    with pytest.raises(ValueError, match="invalid marks"):
        grade_with_local_model(provider, [_criterion()], [representation], [], "")


def test_local_grading_bounds_multi_artifact_text_for_model_context():
    provider = GradingProvider(
        [{"criterion_id": "criterion-1", "marks": 5, "reason": "See report evidence.", "confidence": 0.5}]
    )
    representations = [
        ArtifactRepresentation(
            artifact_id=f"artifact-{index}",
            type="report",
            domain="control_systems",
            ocr_text="Evidence " * 3_000,
            confidence=0.7,
        )
        for index in range(2)
    ]

    grade_with_local_model(provider, [_criterion()], representations, [], "")

    assert sum(len(item["readable_text"]) for item in provider.payload["artifacts"]) <= 12_000
    assert provider.payload["analysis_note"]
