"""Fairness (RQ4) and data-loader tests."""
import numpy as np
import pandas as pd
import pytest

from autolab.data import load_local
from autolab.evaluation import fairness, metrics


def test_fairness_report_columns():
    df = pd.DataFrame({
        "score": [0.9, 0.85, 0.8, 0.3, 0.25, 0.2, 0.87, 0.28],
        "label": [1, 1, 1, 0, 0, 0, 1, 0],
        "group": ["A", "A", "A", "A", "A", "B", "B", "B"],
    })
    rep = fairness.fairness_report(df, higher_is_ai=True,
                                   detector_name="unit-test")
    for col in ("group", "n", "n_human", "n_ai", "fpr_at_target_tpr", "auroc"):
        assert col in rep["table"].columns
    assert 0.0 <= rep["overall_fpr_at_target_tpr"] <= 1.0
    text = fairness.report_text(rep)
    assert "Fairness report" in text and "gap" in text


def test_fairness_gap_detects_planted_bias():
    df = fairness.demo_scores(seed=42)
    rep = fairness.fairness_report(df, higher_is_ai=True,
                                   detector_name="synthetic-demo")
    # the synthetic demo plants higher human-score variance for group B,
    # so its FPR at the common threshold must be worse (higher)
    tbl = rep["table"].set_index("group")
    assert tbl.loc["B_nonnative", "fpr_at_target_tpr"] > \
        tbl.loc["A_native", "fpr_at_target_tpr"]
    assert rep["fairness_gap"] > 0


def test_demo_scores_are_deterministic():
    a = fairness.demo_scores(seed=7)
    b = fairness.demo_scores(seed=7)
    pd.testing.assert_frame_equal(a, b)
    assert set(a["label"].unique()) == {0, 1}


def test_plot_roc_returns_figure(tmp_path):
    import matplotlib.pyplot as plt

    df = fairness.demo_scores(seed=1)
    fig = fairness.plot_roc_by_group(df, out_path=tmp_path / "roc.png")
    assert fig is not None
    assert (tmp_path / "roc.png").stat().st_size > 3000
    plt.close("all")


def test_auroc_matches_fairness_report():
    df = fairness.demo_scores(seed=3)
    rep = fairness.fairness_report(df, higher_is_ai=True)
    assert rep["overall_auroc"] == pytest.approx(
        metrics.auroc(df["score"], df["label"]), rel=1e-6)


# ------------------------------ loaders ------------------------------- #
def test_load_doc_missing_returns_report(tmp_path, monkeypatch):
    from autolab import config

    monkeypatch.setattr(config, "RAW_DIR", tmp_path)
    monkeypatch.setattr(load_local.config, "RAW_DIR", tmp_path)
    df, rep = load_local.load_doc_texts()
    assert df.empty
    assert not rep.ok
    assert rep.missing  # must say what is missing, never invent rows


def test_load_doc_valid(tmp_path, monkeypatch):
    from autolab import config

    (tmp_path / "doc" / "texts" / "UR").mkdir(parents=True)
    (tmp_path / "doc" / "texts" / "UR" / "d1.txt").write_text("hello world")
    (tmp_path / "doc").mkdir(exist_ok=True)
    (tmp_path / "doc" / "labels.csv").write_text(
        "text_id,label,l1_group,source\nd1,0,UR,exam\n")
    monkeypatch.setattr(load_local.config, "RAW_DIR", tmp_path)
    df, rep = load_local.load_doc_texts()
    assert len(df) == 1
    assert rep.ok


def test_create_template_doc(tmp_path, monkeypatch):
    from autolab import config

    monkeypatch.setattr(load_local.config, "RAW_DIR", tmp_path)
    made = load_local.create_template("doc")
    assert any(p.name == "labels.csv" for p in made)
