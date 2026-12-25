import csv
from pathlib import Path

import pytest

from ml.evaluation.integrity_benchmark import evaluate, load_text_records


def _write_dataset(path: Path, rows):
    base_fields = ["text_id", "split", "text", "label", "l1_group", "score_model_a"]
    extra_fields = sorted({key for row in rows for key in row} - set(base_fields))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=base_fields + extra_fields,
        )
        writer.writeheader()
        writer.writerows(rows)


def test_evaluation_compares_methods_and_writes_group_fairness_and_roc(tmp_path):
    dataset = tmp_path / "labels.csv"
    _write_dataset(
        dataset,
        [
            {"text_id": "h1", "split": "test", "text": "Human lab report text.", "label": 0, "l1_group": "UR", "score_model_a": "0.1"},
            {"text_id": "h2", "split": "test", "text": "Human lab report two.", "label": 0, "l1_group": "UR", "score_model_a": "0.7"},
            {"text_id": "a1", "split": "test", "text": "AI report one.", "label": 1, "l1_group": "", "score_model_a": "0.8"},
            {"text_id": "h3", "split": "train", "text": "Excluded training example.", "label": 0, "l1_group": "UR", "score_model_a": "0.1"},
        ],
    )

    results = evaluate(dataset, tmp_path / "results", "test", 0.5, include_repetition_baseline=True)

    assert {item["method"] for item in results} == {"model_a", "repetition_baseline"}
    assert next(item for item in results if item["method"] == "model_a")["false_positive_rate"] == 0.5
    assert (tmp_path / "results" / "metrics.csv").is_file()
    with (tmp_path / "results" / "group_fpr.csv").open(encoding="utf-8", newline="") as handle:
        group_rows = list(csv.DictReader(handle))
    assert {row["method"] for row in group_rows} == {"model_a", "repetition_baseline"}
    assert "<svg" in (tmp_path / "results" / "roc_comparison.svg").read_text(encoding="utf-8")


def test_external_scores_join_by_id_and_require_every_test_sample(tmp_path):
    dataset = tmp_path / "labels.csv"
    _write_dataset(
        dataset,
        [
            {"text_id": "h1", "split": "test", "text": "Human one.", "label": "0", "l1_group": "UR", "score_model_a": "0.1"},
            {"text_id": "a1", "split": "test", "text": "AI one.", "label": "1", "l1_group": "", "score_model_a": "0.9"},
        ],
    )
    external = tmp_path / "scores.csv"
    external.write_text(
        "text_id,method,score\na1,fast_detect,0.8\nh1,fast_detect,0.2\n",
        encoding="utf-8",
    )

    results = evaluate(dataset, tmp_path / "results", "test", 0.5, False, external)

    assert {item["method"] for item in results} == {"model_a", "fast_detect"}
    external.write_text("text_id,method,score\na1,fast_detect,0.8\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing a score"):
        evaluate(dataset, tmp_path / "results", "test", 0.5, False, external)


@pytest.mark.parametrize(
    "row, message",
    [
        ({"text_id": "x", "split": "test", "text": "text", "label": "maybe", "l1_group": "", "score_m": "0.2"}, "label must be"),
        ({"text_id": "x", "split": "test", "text": "text", "label": "0", "l1_group": "", "score_m": "1.1"}, "finite number"),
    ],
)
def test_dataset_validation_rejects_invalid_labels_and_scores(tmp_path, row, message):
    dataset = tmp_path / "labels.csv"
    _write_dataset(dataset, [row])
    with pytest.raises(ValueError, match=message):
        load_text_records(dataset)
