"""Integrity checks for the instructor report only.

Flags are for a person to review. They are not a penalty and they do not change marks.
"""

import ast
import hashlib
from pathlib import Path

from app.modules.retrieval.search import tokenize
from app.modules.vision.families import IMAGE_SUFFIXES
from app.schemas.contracts import IntegrityFlag

COPY_NOTE = (
    "Overlap with another file in this lab. A person must decide what it means. "
    "This is not a penalty."
)
AI_NOTE = (
    "Repetition heuristic only; this score is not a probability of AI authorship. "
    "It is uncalibrated, and formulaic lab language can look repetitive. Human review only."
)


def _kgram_set(text: str, k: int = 5) -> set[str]:
    tokens = tokenize(text)
    if len(tokens) < k:
        return set()
    grams = (" ".join(tokens[index : index + k]) for index in range(len(tokens) - k + 1))
    return {hashlib.sha1(gram.encode("utf-8")).hexdigest()[:16] for gram in grams}


def _jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def repetition_likelihood(text: str) -> float | None:
    """A small statistical screen. Short text is skipped so a brief answer is not flagged."""
    tokens = tokenize(text)
    if len(tokens) < 80:
        return None
    unique_ratio = len(set(tokens)) / len(tokens)
    if unique_ratio >= 0.35:
        return None
    return round(min(0.7, 0.4 + (0.35 - unique_ratio)), 2)


def python_fingerprint(text: str) -> str | None:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    return ast.dump(tree)


def image_fingerprint(path: Path) -> str | None:
    if path.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    try:
        import imagehash
        from PIL import Image
    except ImportError:
        return None
    try:
        return str(imagehash.phash(Image.open(path)))
    except Exception:
        return None


def imagehash_available() -> bool:
    try:
        import imagehash  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        return False
    return True


def screen_artifacts(current: list[dict], peers: list[dict]) -> list[IntegrityFlag]:
    """current and peers items: artifact_id, submission_id, text, path, fingerprint fields."""
    flags: list[IntegrityFlag] = []
    for artifact in current:
        text = artifact.get("text") or ""
        likelihood = repetition_likelihood(text)
        if likelihood is not None:
            flags.append(
                IntegrityFlag(
                    artifact_id=artifact["artifact_id"],
                    kind="repetition",
                    likelihood=likelihood,
                    candidate_source="unknown",
                    matched_region="full text",
                    similarity=likelihood,
                    confidence=0.3,
                    experimental_tool="unknown",
                    note=AI_NOTE,
                )
            )
        own_grams = _kgram_set(text)
        own_ast = python_fingerprint(text) if artifact.get("path", "").endswith(".py") else None
        own_image = artifact.get("image_hash")
        for peer in peers:
            if peer["submission_id"] == artifact["submission_id"]:
                continue
            peer_text = peer.get("text") or ""
            score = _jaccard(own_grams, _kgram_set(peer_text))
            if score >= 0.8 and len(tokenize(text)) >= 20:
                flags.append(
                    IntegrityFlag(
                        artifact_id=artifact["artifact_id"],
                        kind="copied",
                        likelihood=round(score, 2),
                        candidate_source=f"peer:{peer['submission_id']}",
                        matched_region="winnowing k-grams",
                        similarity=round(score, 2),
                        confidence=round(min(0.95, score), 2),
                        experimental_tool="winnowing",
                        note=COPY_NOTE,
                    )
                )
            peer_ast = python_fingerprint(peer_text) if str(peer.get("path", "")).endswith(".py") else None
            if own_ast and peer_ast and own_ast == peer_ast and len(text) > 30:
                flags.append(
                    IntegrityFlag(
                        artifact_id=artifact["artifact_id"],
                        kind="copied",
                        likelihood=0.9,
                        candidate_source=f"peer:{peer['submission_id']}",
                        matched_region="python syntax tree",
                        similarity=0.9,
                        confidence=0.7,
                        experimental_tool="ast",
                        note=COPY_NOTE,
                    )
                )
            peer_image = peer.get("image_hash")
            if own_image and peer_image and own_image == peer_image:
                flags.append(
                    IntegrityFlag(
                        artifact_id=artifact["artifact_id"],
                        kind="copied",
                        likelihood=0.85,
                        candidate_source=f"peer:{peer['submission_id']}",
                        matched_region="image hash",
                        similarity=0.85,
                        confidence=0.6,
                        experimental_tool="imagehash",
                        note=COPY_NOTE,
                    )
                )
    return flags
