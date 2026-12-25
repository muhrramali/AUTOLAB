import pytest

from app.modules.feedback.release import draft_feedback_with_local_model
from app.schemas.contracts import ArtifactRepresentation, Diagnosis, Evidence


class FeedbackProvider:
    def __init__(self, response):
        self.response = response
        self.task = None
        self.payload = None

    def complete_json(self, task, payload):
        self.task = task
        self.payload = payload
        return self.response


def _response():
    return {
        "hint": "Check the gateway value in report.pdf.",
        "explanation": "The submitted value differs from the cited lab note.",
        "solution": "Recheck the gateway against the assigned topology.",
    }


def test_local_feedback_draft_is_grounded_and_labels_demo_data():
    provider = FeedbackProvider(_response())
    diagnosis = Diagnosis(
        error_type="observed_fault",
        location="artifact-1",
        root_cause="The gateway is blank.",
        correction="Set the gateway from the lab topology.",
        evidence_ids=["evidence-1"],
        confidence=0.8,
    )
    evidence = Evidence(
        id="evidence-1",
        kind="submission",
        source="report.pdf",
        page_or_region="Page 2",
        excerpt="Gateway: blank",
    )

    feedback = draft_feedback_with_local_model(
        provider,
        [diagnosis],
        [evidence],
        [],
        [
            ArtifactRepresentation(
                artifact_id="artifact-1",
                type="report",
                domain="networks",
                ocr_text="Gateway: blank",
                confidence=0.8,
            )
        ],
        demo=True,
    )

    assert provider.task == "draft_feedback"
    assert provider.payload["findings"][0]["evidence"][0]["source"] == "report.pdf"
    assert feedback.hint.startswith("DEMO DATA.")
    assert feedback.released_level == "hint"


def test_local_feedback_rejects_missing_or_oversized_drafts():
    provider = FeedbackProvider({"hint": "A hint", "explanation": "", "solution": "A next step"})
    with pytest.raises(ValueError, match="invalid explanation"):
        draft_feedback_with_local_model(provider, [], [], [], [], demo=False)

    provider.response["explanation"] = "x" * 1201
    with pytest.raises(ValueError, match="invalid explanation"):
        draft_feedback_with_local_model(provider, [], [], [], [], demo=False)
