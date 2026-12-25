"""Practice provider. Every result is labelled DEMO DATA.

Only explicit fixture-style filenames create practice findings. Unknown uploads
are left at zero confidence for instructor review instead of being guessed.
"""

from app.schemas.contracts import ArtifactRepresentation, Component


class MockProvider:
    name = "mock"

    def complete_json(self, task: str, payload: dict) -> dict:
        if task == "extract_artifact_broken":
            return {"not": "a representation"}
        filename = str(payload.get("filename") or "upload")
        lowered = filename.lower()
        text = str(payload.get("text") or "")
        ocr_text = str(payload.get("ocr_text") or "")
        if "unsure" in lowered:
            confidence = 0.42
        elif "ok" in lowered:
            confidence = 0.9
        elif "fault" in lowered:
            confidence = 0.8
        else:
            confidence = 0.0
        errors: list[str] = []
        if "fault" in lowered:
            errors.append("DEMO DATA: practice fault for the instructor to review")
        representation = ArtifactRepresentation(
            artifact_id=str(payload.get("artifact_id") or "pending"),
            type=str(payload.get("family") or "report"),
            domain=str(payload.get("domain") or "general"),
            components=[Component(name=filename, kind="upload", value=None)],
            connections=[],
            values=[],
            error_messages=errors,
            ocr_text=ocr_text or text[:2000],
            regions=[],
            confidence=confidence,
            demo_label="DEMO DATA",
        )
        return representation.model_dump()
