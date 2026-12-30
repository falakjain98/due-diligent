"""Error-bar tests: known answers for the bootstrap, McNemar and kappa."""
import math

import pytest

from due_diligent.stats import agreement, bootstrap_ci, mcnemar_exact, paired_bootstrap_diff

def test_bootstrap_ci_brackets_the_mean_and_shrinks_with_more_data():
    small = [1, 0] * 10            # 50% on 20 questions
    large = [1, 0] * 200           # 50% on 400 questions
    mean, low, high = bootstrap_ci(small)
    assert mean == 0.5 and low < 0.5 < high
    _, low_l, high_l = bootstrap_ci(large)
    assert (high_l - low_l) < (high - low) / 3

def test_bootstrap_ci_ignores_nan_and_is_repeatable():
    assert bootstrap_ci([1, 1, float("nan")])[:1] == (1.0,)
    assert bootstrap_ci([1, 0, 1, 0, 0]) == bootstrap_ci([1, 0, 1, 0, 0])   # same seed, same interval

def test_paired_diff_sees_a_consistent_small_gain():
    before = [0.5] * 30
    after = [0.6] * 30             # every question up by 0.1: tiny, but perfectly consistent
    diff, low, high = paired_bootstrap_diff(before, after)
    assert diff == pytest.approx(0.1) and low == pytest.approx(0.1) and high == pytest.approx(0.1)

def test_paired_diff_includes_zero_when_flips_cancel():
    before = [1, 0] * 10
    after = [0, 1] * 10            # 10 fixed, 10 broken: same average
    diff, low, high = paired_bootstrap_diff(before, after)
    assert diff == 0 and low < 0 < high

def test_paired_diff_needs_same_questions():
    with pytest.raises(ValueError):
        paired_bootstrap_diff([1, 0], [1])

def test_mcnemar_counts_only_flips():
    fixed, broken, p = mcnemar_exact([0, 0, 0, 1, 1], [1, 1, 1, 1, 1])
    assert (fixed, broken) == (3, 0)
    assert p == pytest.approx(0.25)            # 3 heads in 3 tosses: 2 * 1/8
    assert mcnemar_exact([1, 0], [1, 0]) == (0, 0, 1.0)
    _, _, p = mcnemar_exact([0] * 10 + [1] * 5, [1] * 10 + [1] * 5)
    assert p < 0.01                            # 10 fixed, 0 broken: not luck

def test_mcnemar_skips_partly_and_missing():
    assert mcnemar_exact([0.5, float("nan"), 0], [1, 1, 1])[:2] == (1, 0)

def test_agreement_and_kappa():
    share, kappa, n = agreement(["yes", "no", "yes", "no"], ["yes", "no", "yes", "no"])
    assert (share, kappa, n) == (1.0, 1.0, 4)
    share, kappa, n = agreement(["yes", "yes", "no", "no"], ["yes", "no", "yes", "no"])
    assert share == 0.5 and kappa == pytest.approx(0.0)      # what coin flips would give
    share, _, n = agreement(["yes", "", None, "no"], ["yes", "no", "yes", float("nan")])
    assert (share, n) == (1.0, 1)
    assert math.isnan(agreement([], [])[0])