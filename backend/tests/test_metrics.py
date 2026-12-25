"""The metric helpers do arithmetic. They do not stand in for a study."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ml.evaluation.metrics import binary_f1, mean_absolute_error, quadratic_weighted_kappa


def test_f1_and_mae():
    assert binary_f1([1, 0, 1], [1, 0, 0]) == 2 / 3
    assert mean_absolute_error([10, 8], [8, 8]) == 1


def test_kappa_perfect():
    assert quadratic_weighted_kappa([1, 2, 3], [1, 2, 3]) == 1
