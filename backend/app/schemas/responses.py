"""JSON shapes returned by the API."""

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CriterionOut(BaseModel):
    id: str
    name: str
    description: str
    max_marks: float
    position: int


class LabOut(BaseModel):
    id: str
    code: str
    title: str
    domain: str
    artifact_family: str
    verification_tier: str
    expected_solution: str
    criteria: list[CriterionOut] = Field(default_factory=list)


class SubmissionStatusOut(BaseModel):
    id: str
    lab_id: str
    status: str
    failed_modules: list[str]
    demo_label: str
    created_at: str
