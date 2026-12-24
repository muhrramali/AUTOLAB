"""Validation for teacher-authored, weighted grading rubrics."""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation


def parse_weighted_rubric(raw: str | list[dict]) -> list[dict]:
    """Return normalized criteria whose maximum points total exactly 100."""
    try:
        criteria = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise ValueError("Weighted rubric must be valid JSON.") from exc

    if not isinstance(criteria, list) or not criteria:
        raise ValueError("Add at least one weighted rubric criterion.")
    if len(criteria) > 20:
        raise ValueError("A weighted rubric may contain at most 20 criteria.")

    normalized = []
    names = set()
    total = Decimal("0")
    for index, item in enumerate(criteria, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Rubric criterion {index} must be a JSON object.")
        name = item.get("criterion")
        description = item.get("description")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise ValueError(
                f"Rubric criterion {index} needs a name of 1-120 characters."
            )
        if (
            not isinstance(description, str)
            or not description.strip()
            or len(description.strip()) > 1_000
        ):
            raise ValueError(
                f"Rubric criterion '{name.strip()}' needs a description "
                "of 1-1,000 characters."
            )
        key = " ".join(name.casefold().split())
        if key in names:
            raise ValueError(f"Rubric criterion names must be unique: {name.strip()}.")
        names.add(key)
        try:
            points = Decimal(str(item.get("max_points")))
        except (InvalidOperation, ValueError):
            raise ValueError(
                f"Rubric criterion '{name.strip()}' needs numeric max_points."
            ) from None
        if not points.is_finite() or points <= 0 or points > 100:
            raise ValueError(
                f"Rubric criterion '{name.strip()}' max_points must be "
                "greater than 0 and at most 100."
            )
        total += points
        normalized.append(
            {
                "criterion": name.strip(),
                "max_points": float(points),
                "description": description.strip(),
            }
        )

    if total != Decimal("100"):
        raise ValueError(
            f"Weighted rubric maximum must total 100 points; it currently totals {total}."
        )
    return normalized
