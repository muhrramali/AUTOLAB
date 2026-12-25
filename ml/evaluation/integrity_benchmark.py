"""Evaluate AI-text scores on a labeled, held-out CSV without downloading data."""

from __future__ import annotations

import argparse
import csv
import math
import re
from dataclasses import dataclass
from pathlib import Path

from app.modules.integrity.screen import repetition_likelihood


REQUIRED_COLUMNS = {"text_id", "split", "text", "label", "l1_group"}
SCORE_PREFIX = "score_"


@dataclass(frozen=True)
class TextRecord:
    text_id: str
    split: str
    text: str
    label: int
    l1_group: str
    scores: dict[str, float]


def _parse_score(value: str, column: str, row_number: int) -> float:
    try:
        score = float(value)
    except ValueError as exc:
        raise ValueError(f"Row {row_number}: {column} must be a number in [0, 1].") from exc
    if not math.isfinite(score) or not 0 <= score <= 1:
        raise ValueError(f"Row {row_number}: {column} must be a finite number in [0, 1].")
    return score


def load_text_records(path: Path) -> list[TextRecord]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = sorted(REQUIRED_COLUMNS - columns)
        if missing:
            raise ValueError(f"Dataset is missing required columns: {', '.join(missing)}.")
        score_columns = sorted(column for column in columns if column.startswith(SCORE_PREFIX))
        records: list[TextRecord] = []
        seen: set[str] = set()
        for row_number, row in enumerate(reader, start=2):
            text_id = (row.get("text_id") or "").strip()
            if not text_id:
                raise ValueError(f"Row {row_number}: text_id is required.")
            if text_id in seen:
                raise ValueError(f"Row {row_number}: duplicate text_id {text_id!r}.")
            seen.add(text_id)
            split = (row.get("split") or "").strip().lower()
            if split not in {"train", "calibration", "test"}:
                raise ValueError(f"Row {row_number}: split must be train, calibration, or test.")
            raw_label = (row.get("label") or "").strip()
            if raw_label not in {"0", "1"}:
                raise ValueError(f"Row {row_number}: label must be 0 (human) or 1 (AI-generated).")
            text = row.get("text") or ""
            if not text.strip():
                raise ValueError(f"Row {row_number}: text is required.")
            scores = {
                column[len(SCORE_PREFIX) :]: _parse_score(row.get(column) or "", column, row_number)
                for column in score_columns
            }
            records.append(
                TextRecord(
                    text_id=text_id,
                    split=split,
                    text=text,
                    label=int(raw_label),
                    l1_group=(row.get("l1_group") or "").strip(),
                    scores=scores,
                )
            )
    if not records:
        raise ValueError("The text dataset contains no rows.")
    return records


def load_detector_scores(path: Path) -> dict[str, dict[str, float]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = {"text_id", "method", "score"} - columns
        if missing:
            raise ValueError(f"Detector score file is missing required columns: {', '.join(sorted(missing))}.")
        results: dict[str, dict[str, float]] = {}
        for row_number, row in enumerate(reader, start=2):
            text_id = (row.get("text_id") or "").strip()
            method = (row.get("method") or "").strip()
            if not text_id or not method:
                raise ValueError(f"Row {row_number}: text_id and method are required.")
            scores = results.setdefault(text_id, {})
            if method in scores:
                raise ValueError(f"Row {row_number}: duplicate score for {text_id!r} and {method!r}.")
            scores[method] = _parse_score(row.get("score") or "", "score", row_number)
    if not results:
        raise ValueError("The detector score file contains no rows.")
    return results


def _roc_points(labels: list[int], scores: list[float]) -> tuple[list[tuple[float, float]], float]:
    positives = sum(labels)
    negatives = len(labels) - positives
    if not positives or not negatives:
        raise ValueError("The selected split must contain both human and AI-generated examples.")
    points = [(0.0, 0.0)]
    for threshold in sorted(set(scores), reverse=True):
        predicted = [score >= threshold for score in scores]
        true_positive = sum(label == 1 and prediction for label, prediction in zip(labels, predicted))
        false_positive = sum(label == 0 and prediction for label, prediction in zip(labels, predicted))
        points.append((false_positive / negatives, true_positive / positives))
    points.append((1.0, 1.0))
    points = sorted(set(points))
    auc = sum(
        (right[0] - left[0]) * (left[1] + right[1]) / 2
        for left, right in zip(points, points[1:])
    )
    return points, auc


def _metrics(labels: list[int], scores: list[float], threshold: float) -> dict[str, float | int]:
    points, auc = _roc_points(labels, scores)
    del points
    predicted = [score >= threshold for score in scores]
    tp = sum(label == 1 and guess for label, guess in zip(labels, predicted))
    fp = sum(label == 0 and guess for label, guess in zip(labels, predicted))
    fn = sum(label == 1 and not guess for label, guess in zip(labels, predicted))
    tn = sum(label == 0 and not guess for label, guess in zip(labels, predicted))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "n": len(labels),
        "threshold": threshold,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
        "auroc": auc,
    }


def _write_roc_svg(path: Path, curves: dict[str, tuple[list[tuple[float, float]], float]]) -> None:
    width, height, margin = 720, 520, 64
    colors = ["#3468c0", "#d97706", "#16835d", "#9b4bb5", "#c24155", "#53657c"]
    plot_width = width - 2 * margin
    plot_height = height - 2 * margin
    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="360" y="28" text-anchor="middle" font-family="sans-serif" font-size="18">ROC comparison (held-out split)</text>',
        f'<path d="M {margin} {margin} V {height-margin} H {width-margin}" fill="none" stroke="#344054"/>',
        f'<path d="M {margin} {height-margin} L {width-margin} {margin}" fill="none" stroke="#b8c1cc" stroke-dasharray="5 5"/>',
        f'<text x="{width//2}" y="{height-12}" text-anchor="middle" font-family="sans-serif" font-size="13">False positive rate</text>',
        f'<text x="18" y="{height//2}" transform="rotate(-90 18 {height//2})" text-anchor="middle" font-family="sans-serif" font-size="13">True positive rate</text>',
    ]
    for index, (name, (points, auc)) in enumerate(curves.items()):
        color = colors[index % len(colors)]
        path_points = " ".join(
            f"{margin + x * plot_width:.1f},{height - margin - y * plot_height:.1f}"
            for x, y in points
        )
        elements.append(f'<polyline points="{path_points}" fill="none" stroke="{color}" stroke-width="2"/>')
        legend_y = margin + 18 * (index + 1)
        safe_name = re.sub(r"[^A-Za-z0-9_. -]", "", name)
        elements.append(f'<text x="{margin + 10}" y="{legend_y}" fill="{color}" font-family="sans-serif" font-size="12">{safe_name} (AUC {auc:.3f})</text>')
    elements.append("</svg>")
    path.write_text("\n".join(elements), encoding="utf-8")


def evaluate(
    input_csv: Path,
    output_dir: Path,
    split: str,
    threshold: float,
    include_repetition_baseline: bool,
    scores_csv: Path | None = None,
) -> list[dict[str, str | float | int]]:
    all_records = load_text_records(input_csv)
    records = [item for item in all_records if item.split == split]
    labels = [item.label for item in records]
    if len(set(labels)) != 2:
        raise ValueError(f"The {split!r} split must contain both human and AI-generated examples.")

    method_names = sorted({name for item in records for name in item.scores})
    score_sets: dict[str, list[float]] = {
        name: [item.scores[name] for item in records] for name in method_names
    }
    if scores_csv is not None:
        all_ids = {item.text_id for item in all_records}
        external_scores = load_detector_scores(scores_csv)
        unknown_ids = sorted(set(external_scores) - all_ids)
        if unknown_ids:
            raise ValueError(f"Detector scores contain unknown text_id {unknown_ids[0]!r}.")
        for method in sorted({method for values in external_scores.values() for method in values}):
            if method in score_sets:
                raise ValueError(f"Detector method {method!r} is present in both score inputs.")
            missing_ids = [item.text_id for item in records if method not in external_scores.get(item.text_id, {})]
            if missing_ids:
                raise ValueError(f"Detector {method!r} is missing a score for {missing_ids[0]!r} in split {split!r}.")
            score_sets[method] = [external_scores[item.text_id][method] for item in records]
    if include_repetition_baseline:
        score_sets["repetition_baseline"] = [
            repetition_likelihood(item.text) or 0.0 for item in records
        ]
    if not score_sets:
        raise ValueError("No score_<method> columns found. Supply detector scores or enable the repetition baseline.")

    output_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, str | float | int]] = []
    curves: dict[str, tuple[list[tuple[float, float]], float]] = {}
    for name, scores in score_sets.items():
        curve, _auc = _roc_points(labels, scores)
        curves[name] = (curve, _auc)
        row: dict[str, str | float | int] = {"split": split, "method": name}
        row.update(_metrics(labels, scores, threshold))
        results.append(row)
    with (output_dir / "metrics.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)

    group_rows: list[dict[str, str | int | float]] = []
    groups = sorted({item.l1_group for item in records if item.l1_group})
    for name, scores in score_sets.items():
        for group in groups:
            selected = [(item.label, score) for item, score in zip(records, scores) if item.l1_group == group and item.label == 0]
            if not selected:
                continue
            false_positives = sum(score >= threshold for _, score in selected)
            group_rows.append(
                {
                    "method": name,
                    "l1_group": group,
                    "human_count": len(selected),
                    "false_positive_count": false_positives,
                    "false_positive_rate": false_positives / len(selected),
                }
            )
    with (output_dir / "group_fpr.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["method", "l1_group", "human_count", "false_positive_count", "false_positive_rate"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(group_rows)
    _write_roc_svg(output_dir / "roc_comparison.svg", curves)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path, help="Labeled text CSV with split, label, and optional score_<method> columns.")
    parser.add_argument("--split", choices=("train", "calibration", "test"), default="test")
    parser.add_argument("--threshold", type=float, default=0.5, help="Score threshold for binary metrics.")
    parser.add_argument("--include-repetition-baseline", action="store_true")
    parser.add_argument("--scores-csv", type=Path, help="Optional long-form detector scores: text_id,method,score.")
    parser.add_argument("--output-dir", type=Path, default=Path("data/benchmarks/results/text"))
    args = parser.parse_args()
    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1.")
    results = evaluate(
        args.csv_path,
        args.output_dir,
        args.split,
        args.threshold,
        args.include_repetition_baseline,
        args.scores_csv,
    )
    for item in results:
        print(
            f"{item['method']}: n={item['n']} F1={item['f1']:.3f} "
            f"FPR={item['false_positive_rate']:.3f} AUROC={item['auroc']:.3f}"
        )
    print(f"Wrote benchmark metrics and ROC graph to {args.output_dir}")


if __name__ == "__main__":
    main()
