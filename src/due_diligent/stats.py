"""Error bars for eval results: is a change a real improvement, or noise from a small question set?

All the comparisons are *paired*: two runs answer the same questions, so we compare them
question by question. That removes the "some questions are just hard" variation and makes
small samples (50 questions) say much more than two unpaired averages would.

  bootstrap_ci           a 95% interval for one run's rate
  paired_bootstrap_diff  a 95% interval for (after - before), resampling questions
  mcnemar_exact          a p-value for a yes/no metric: did more questions flip to right than to wrong?
  agreement              how often two graders (you and the judge) agree, and Cohen's kappa
"""
from __future__ import annotations

from math import comb

import numpy as np


def _clean(values) -> np.ndarray:
    array = np.asarray(values, dtype=float)
    return array[~np.isnan(array)]


def bootstrap_ci(values, n_boot: int = 10_000, confidence: float = 0.95,
                 seed: int = 0) -> tuple[float, float, float]:
    """(mean, low, high): resample the questions with replacement n_boot times, take the middle 95% of means.

    NaN (a question the metric doesn't apply to) is left out first.
    """
    data = _clean(values)
    if len(data) == 0:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    means = data[rng.integers(0, len(data), size=(n_boot, len(data)))].mean(axis=1)
    tail = (1 - confidence) / 2 * 100
    return float(data.mean()), float(np.percentile(means, tail)), float(np.percentile(means, 100 - tail))


def paired_bootstrap_diff(before, after, n_boot: int = 10_000, confidence: float = 0.95,
                          seed: int = 0) -> tuple[float, float, float]:
    """(after - before, low, high) for the same questions in two runs.

    Each resample draws questions (not answers), keeping each question's before and after
    together. If the interval includes 0, the data can't tell the change from no change.
    Questions missing in either run are left out.
    """
    a, b = np.asarray(before, dtype=float), np.asarray(after, dtype=float)
    if a.shape != b.shape:
        raise ValueError("before and after must cover the same questions, in the same order")
    keep = ~(np.isnan(a) | np.isnan(b))
    diffs = b[keep] - a[keep]
    if len(diffs) == 0:
        return (float("nan"),) * 3
    rng = np.random.default_rng(seed)
    means = diffs[rng.integers(0, len(diffs), size=(n_boot, len(diffs)))].mean(axis=1)
    tail = (1 - confidence) / 2 * 100
    return float(diffs.mean()), float(np.percentile(means, tail)), float(np.percentile(means, 100 - tail))


def mcnemar_exact(before, after) -> tuple[int, int, float]:
    """(fixed, broken, p) for a yes/no metric (1 = right) on the same questions.

    Only questions that changed carry information: `fixed` went 0 -> 1, `broken` went 1 -> 0.
    If the change did nothing, each flip is a coin toss, so p is the chance of a split at
    least this lopsided from fair coins (two-sided exact binomial test). Values other than
    0 and 1 (a "partly" 0.5) and missing values are left out.
    """
    fixed = broken = 0
    for x, y in zip(before, after):
        if x in (0, 1) and y in (0, 1) and x != y:
            fixed += y == 1
            broken += y == 0
    flips = fixed + broken
    if flips == 0:
        return 0, 0, 1.0
    tail = sum(comb(flips, k) for k in range(min(fixed, broken) + 1)) / 2 ** flips
    return fixed, broken, min(1.0, 2 * tail)


def agreement(first, second) -> tuple[float, float, int]:
    """(share that agree, Cohen's kappa, n) for two graders' labels on the same items.

    Kappa corrects for agreeing by luck: 0 = no better than chance, 1 = perfect. Empty
    labels on either side are left out. Rough reading: above 0.6 is good for an LLM judge.
    """
    pairs = [(a, b) for a, b in zip(first, second)
             if a not in (None, "") and b not in (None, "") and a == a and b == b]  # a == a drops NaN
    n = len(pairs)
    if n == 0:
        return float("nan"), float("nan"), 0
    observed = sum(a == b for a, b in pairs) / n
    labels = {label for pair in pairs for label in pair}
    expected = sum((sum(a == label for a, _ in pairs) / n) * (sum(b == label for _, b in pairs) / n)
                   for label in labels)
    kappa = 1.0 if expected == 1 else (observed - expected) / (1 - expected)
    return observed, kappa, n