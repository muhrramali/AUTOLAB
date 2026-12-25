"""Shared data contracts.

These shapes are the language between vision, retrieval, grading, and the web pages.
Mock mode adds demo_label = "DEMO DATA" so a practice result is never mistaken for a study result.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Component(BaseModel):
    name: str
    kind: str
    value: str | None = None


class Connection(BaseModel):
    source: str
    target: str
    label: str | None = None


class Region(BaseModel):
    page_or_region: str
    # x, y, width, height in pixels. Empty when the file has no picture region.
    box: list[float] = Field(default_factory=list)
    text: str = ""


class ArtifactRepresentation(BaseModel):
    artifact_id: str
    type: str
    domain: str
    components: list[Component] = Field(default_factory=list)
    connections: list[Connection] = Field(default_factory=list)
    values: list[str] = Field(default_factory=list)
    error_messages: list[str] = Field(default_factory=list)
    ocr_text: str = ""
    regions: list[Region] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    demo_label: str | None = None


class Evidence(BaseModel):
    id: str
    kind: Literal["submission", "knowledge"]
    source: str
    page_or_region: str
    excerpt: str


class Diagnosis(BaseModel):
    error_type: str
    location: str
    root_cause: str
    correction: str
    # A diagnosis with no evidence is invalid and must not be saved.
    evidence_ids: list[str] = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)


class CriterionScore(BaseModel):
    criterion_id: str
    marks: float
    max_marks: float
    reason: str
    confidence: float = Field(ge=0, le=1)
    needs_review: bool


class IntegrityFlag(BaseModel):
    artifact_id: str
    kind: Literal["ai_generated", "repetition", "copied"]
    likelihood: float = Field(ge=0, le=1)
    candidate_source: str
    matched_region: str
    similarity: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    experimental_tool: str = "unknown"
    note: str = (
        "Probability flag for human review. This is not an accusation and it is not a penalty."
    )


class Feedback(BaseModel):
    hint: str
    explanation: str
    solution: str
    released_level: Literal["hint", "explanation", "solution"] = "hint"
