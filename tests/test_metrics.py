"""Metric correctness tests (hand-computed expected values)."""
import numpy as np
import pytest

from autolab.evaluation import metrics


def test_auroc_perfect_and_reversed():
    labels = [1, 1, 0, 0]
    assert metrics.auroc([0.9, 0.8, 0.7, 0.6], labels) == pytest.approx(1.0)
    assert metrics.auroc([0.6, 0.7, 0.8, 0.9], labels) == pytest.approx(0.0)
    # ties -> 0.5
    assert metrics.auroc([0.5, 0.5, 0.5, 0.5], labels) == pytest.approx(0.5)


def test_auroc_mixed():
    # positives: 0.9, 0.3; negatives: 0.8, 0.2
    # pairs: (0.9>0.8,1) (0.9>0.2,1) (0.3>0.8,0) (0.3>0.2,1) -> 3/4
    assert metrics.auroc([0.9, 0.3, 0.8, 0.2], [1, 1, 0, 0]) == pytest.approx(0.75)


def test_fpr_at_tpr():
    scores = [0.9, 0.8, 0.7, 0.6]
    labels = [1, 1, 0, 0]
    thr, fpr, tpr = metrics.fpr_at_tpr(scores, labels, target_tpr=0.95)
    assert tpr == pytest.approx(1.0)
    assert fpr == pytest.approx(0.0)
    assert thr == pytest.approx(0.8)
    # inverted direction (lower = AI, e.g. Binoculars)
    thr2, fpr2, tpr2 = metrics.fpr_at_tpr([0.1, 0.2, 0.3, 0.4], labels,
                                          0.95, higher_is_ai=False)
    assert thr2 == pytest.approx(0.2)
    assert fpr2 == pytest.approx(0.0)


def test_confusion():
    c = metrics.confusion_at_threshold([0.9, 0.2, 0.8, 0.3], [1, 0, 0, 1], 0.5)
    assert (c["tp"], c["fp"], c["fn"], c["tn"]) == (1, 1, 1, 1)
    assert c["tpr"] == pytest.approx(0.5)
    assert c["fpr"] == pytest.approx(0.5)


def test_cohen_kappa_hand_computed():
    # A=[1,1,0,0,1,0], B=[1,0,0,0,1,0]: po=5/6, pe=0.5, kappa=2/3
    a = [1, 1, 0, 0, 1, 0]
    b = [1, 0, 0, 0, 1, 0]
    assert metrics.cohen_kappa(a, b) == pytest.approx(2 / 3, abs=1e-9)
    assert metrics.cohen_kappa(a, a) == pytest.approx(1.0)


def test_correlations():
    x = [1, 2, 3, 4, 5]
    y = [2, 4, 6, 8, 10]
    assert metrics.pearson(x, y) == pytest.approx(1.0)
    assert metrics.spearman(x, y) == pytest.approx(1.0)
    y2 = [10, 8, 6, 4, 2]
    assert metrics.pearson(x, y2) == pytest.approx(-1.0)
    # monotonic but non-linear -> spearman 1
    assert metrics.spearman(x, [1, 8, 27, 64, 125]) == pytest.approx(1.0)


def test_error_metrics():
    assert metrics.mae([1, 2], [2, 4]) == pytest.approx(1.5)
    assert metrics.rmse([1, 2], [2, 4]) == pytest.approx(np.sqrt(2.5))
    assert metrics.agreement_rate([10, 20], [14, 26], tol=5) == pytest.approx(0.5)
    assert metrics.agreement_rate([10, 20], [14, 25], tol=5) == pytest.approx(1.0)
