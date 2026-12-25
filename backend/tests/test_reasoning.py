"""A diagnosis with no supporting quote must be dropped."""

from app.modules.reasoning.engine import verify
from app.schemas.contracts import Diagnosis, Evidence


def test_unsupported_claim_is_dropped():
    evidence = Evidence(
        id="e1",
        kind="submission",
        source="file.txt",
        page_or_region="file.txt",
        excerpt="the gateway is correct",
    )
    claim = Diagnosis(
        error_type="observed_fault",
        location="file.txt",
        root_cause="the clock pin is floating",
        correction="add a pull-up",
        evidence_ids=["missing"],
        confidence=0.4,
    )
    kept, notes = verify([claim], {evidence.id: evidence})
    assert kept == []
    assert notes


def test_supported_claim_is_kept():
    evidence = Evidence(
        id="e1",
        kind="submission",
        source="file.txt",
        page_or_region="file.txt",
        excerpt="practice fault on the gateway",
    )
    claim = Diagnosis(
        error_type="observed_fault",
        location="file.txt",
        root_cause="practice fault on the gateway does not match the expected solution",
        correction="fix the gateway",
        evidence_ids=["e1"],
        confidence=0.8,
    )
    kept, notes = verify([claim], {evidence.id: evidence})
    assert len(kept) == 1
    assert notes == []
