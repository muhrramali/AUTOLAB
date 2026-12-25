"""Request bodies for the HTTP API."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RegisterIn(BaseModel):
    # A client may send "role": "instructor". That field is ignored.
    model_config = ConfigDict(extra="ignore")

    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=200)


class LoginIn(BaseModel):
    email: str
    password: str


class LabIn(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    title: str = Field(min_length=2, max_length=255)
    domain: str
    artifact_family: str
    verification_tier: str
    expected_solution: str = ""
    # Optional on create. When omitted, the lab starts with one criterion.
    criteria: list[CriterionIn] | None = None


class CriterionIn(BaseModel):
    id: str | None = None
    name: str
    description: str = ""
    max_marks: float = Field(gt=0, le=100)
    position: int = 0


class RubricIn(BaseModel):
    criteria: list[CriterionIn]


class ReviewScoreIn(BaseModel):
    criterion_id: str
    marks: float = Field(ge=0)


class FeedbackDraftIn(BaseModel):
    hint: str = Field(min_length=1, max_length=1500)
    explanation: str = Field(min_length=1, max_length=1500)
    solution: str = Field(min_length=1, max_length=1500)

    @field_validator("hint", "explanation", "solution")
    @classmethod
    def trim_feedback(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Feedback cannot be empty.")
        return cleaned


class ReviewIn(BaseModel):
    comment: str = ""
    approved: bool = False
    scores: list[ReviewScoreIn] = Field(default_factory=list)
    feedback: FeedbackDraftIn | None = None
    # hint, explanation, or solution. Omit to leave the current release as it is.
    released_level: str | None = None


class AnalyzeIn(BaseModel):
    artifact_id: str | None = None
