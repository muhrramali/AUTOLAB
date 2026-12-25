"""Print metrics for a tiny built-in table.

DEMO DATA: these numbers come from the lists in this file.
They are not results from a student study, and they are not model accuracy.
"""

from ml.evaluation.metrics import (
    binary_f1,
    false_positive_rate,
    mean_absolute_error,
    quadratic_weighted_kappa,
    roc_auc,
)


def main() -> None:
    truth = [1, 0, 1, 0]
    predicted = [1, 0, 0, 0]
    grades_true = [8, 7, 5]
    grades_pred = [7, 7, 4]
    print("DEMO DATA — fixture only, not a study result")
    print(f"F1 {binary_f1(truth, predicted):.3f}")
    print(f"FPR {false_positive_rate(truth, predicted):.3f}")
    print(f"MAE {mean_absolute_error(grades_true, grades_pred):.3f}")
    print(f"AUC {roc_auc(truth, [0.9, 0.2, 0.4, 0.1]):.3f}")
    print(f"kappa {quadratic_weighted_kappa(grades_true, grades_pred):.3f}")


if __name__ == "__main__":
    main()
