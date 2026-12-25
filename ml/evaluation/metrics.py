"""Metric helpers for a later study.

These functions only do arithmetic on the lists you pass in.
They do not invent study results.
"""


def binary_f1(y_true: list[int], y_pred: list[int]) -> float:
    pairs = list(zip(y_true, y_pred))
    tp = sum(1 for truth, pred in pairs if truth == 1 and pred == 1)
    fp = sum(1 for truth, pred in pairs if truth == 0 and pred == 1)
    fn = sum(1 for truth, pred in pairs if truth == 1 and pred == 0)
    if tp == 0:
        return 0.0
    precision = tp / (tp + fp)
    recall = tp / (tp + fn)
    return 2 * precision * recall / (precision + recall)


def false_positive_rate(y_true: list[int], y_pred: list[int]) -> float:
    negatives = [pred for truth, pred in zip(y_true, y_pred) if truth == 0]
    if not negatives:
        return 0.0
    return sum(negatives) / len(negatives)


def mean_absolute_error(y_true: list[float], y_pred: list[float]) -> float:
    if not y_true:
        return 0.0
    return sum(abs(truth - pred) for truth, pred in zip(y_true, y_pred)) / len(y_true)


def roc_auc(y_true: list[int], scores: list[float]) -> float:
    """Mann–Whitney AUC. Returns 0 when a class is missing."""
    positives = [score for truth, score in zip(y_true, scores) if truth == 1]
    negatives = [score for truth, score in zip(y_true, scores) if truth == 0]
    if not positives or not negatives:
        return 0.0
    wins = 0.0
    for positive in positives:
        for negative in negatives:
            if positive > negative:
                wins += 1
            elif positive == negative:
                wins += 0.5
    return wins / (len(positives) * len(negatives))


def quadratic_weighted_kappa(y_true: list[int], y_pred: list[int]) -> float:
    """Cohen's quadratic weighted kappa for integer labels."""
    labels = sorted(set(y_true) | set(y_pred))
    if len(labels) < 2:
        return 1.0 if y_true == y_pred else 0.0
    index = {label: position for position, label in enumerate(labels)}
    size = len(labels)
    observed = [[0.0 for _ in range(size)] for _ in range(size)]
    for truth, pred in zip(y_true, y_pred):
        observed[index[truth]][index[pred]] += 1
    total = sum(sum(row) for row in observed) or 1.0
    true_hist = [sum(observed[row][col] for col in range(size)) for row in range(size)]
    pred_hist = [sum(observed[row][col] for row in range(size)) for col in range(size)]
    expected = [[true_hist[row] * pred_hist[col] / total for col in range(size)] for row in range(size)]
    weights = [
        [((row - col) ** 2) / ((size - 1) ** 2) for col in range(size)]
        for row in range(size)
    ]
    observed_score = sum(weights[row][col] * observed[row][col] for row in range(size) for col in range(size))
    expected_score = sum(weights[row][col] * expected[row][col] for row in range(size) for col in range(size))
    if expected_score == 0:
        return 1.0
    return 1 - observed_score / expected_score
