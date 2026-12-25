"""Turn a file reading into diagnoses, then drop any claim the evidence does not support."""

from app.modules.retrieval.search import tokenize
from app.schemas.contracts import ArtifactRepresentation, Diagnosis, Evidence


def build_diagnoses(
    representation: ArtifactRepresentation,
    expected_solution: str,
    knowledge: list[Evidence],
    submission_evidence: list[Evidence],
) -> list[Diagnosis]:
    """One diagnosis per fault message. Each one points at a quote from the file."""
    diagnoses: list[Diagnosis] = []
    expected = expected_solution.strip() or "the lab expected solution"
    for message in representation.error_messages:
        evidence_ids = [item.id for item in submission_evidence if message in item.excerpt]
        message_tokens = set(tokenize(message))
        for item in knowledge:
            if message_tokens & set(tokenize(item.excerpt)):
                evidence_ids.append(item.id)
                break
        if not evidence_ids and submission_evidence:
            evidence_ids.append(submission_evidence[0].id)
        diagnoses.append(
            Diagnosis(
                error_type="observed_fault",
                location=representation.artifact_id,
                root_cause=(
                    f"{message} The file does not match the expected solution: {expected[:240]}"
                ),
                correction=(
                    "Change the submitted file so it follows the expected solution "
                    "and the course note quoted with this fault."
                ),
                evidence_ids=evidence_ids,
                confidence=representation.confidence,
            )
        )
    return diagnoses


def verify(diagnoses: list[Diagnosis], evidence_by_id: dict[str, Evidence]) -> tuple[list[Diagnosis], list[str]]:
    """Keep a diagnosis only when one of its quotes shares words with the claim."""
    kept: list[Diagnosis] = []
    notes: list[str] = []
    for item in diagnoses:
        if not item.evidence_ids:
            notes.append("reasoning: dropped a claim with no evidence")
            continue
        claim_tokens = set(tokenize(f"{item.error_type} {item.root_cause} {item.location}"))
        supported = False
        for evidence_id in item.evidence_ids:
            evidence = evidence_by_id.get(evidence_id)
            if evidence is None:
                continue
            if claim_tokens & set(tokenize(evidence.excerpt)):
                supported = True
                break
        if supported:
            kept.append(item)
        else:
            notes.append("reasoning: dropped a claim because the evidence did not support it")
    return kept, notes
