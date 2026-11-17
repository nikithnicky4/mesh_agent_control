"""Tests for the statistics, checked against values computed by hand or published.

A statistics module that is wrong is worse than none: every number in the results
section would be wrong in the same direction and nothing in the pipeline would notice.
So each test here pins a value that can be verified independently -- a textbook
example, an exact enumeration, or an identity that must hold for any correct
implementation.
"""

from __future__ import annotations

import math

import pytest

from experiments.stats import (
    ALPHA,
    a12,
    compare,
    describe,
    holm,
    mannwhitneyu,
    rank,
)


# --- descriptives ------------------------------------------------------------------


def test_median_range_and_iqr_of_a_known_sample() -> None:
    d = describe([1, 2, 3, 4])
    assert d.n == 4
    assert d.median == 2.5
    assert (d.minimum, d.maximum) == (1.0, 4.0)
    # Type-7 quantiles: q1 = 1.75, q3 = 3.25.
    assert d.q1 == pytest.approx(1.75)
    assert d.q3 == pytest.approx(3.25)
    assert d.iqr == pytest.approx(1.5)


def test_describing_nothing_is_an_error_not_a_zero() -> None:
    """A silent 0.0 would appear in the paper as a measurement."""
    with pytest.raises(ValueError):
        describe([])


# --- ranking -----------------------------------------------------------------------


def test_ties_get_mid_ranks() -> None:
    """Censored runs are tied at the maximum; breaking those ties would invent data."""
    assert rank([10.0, 20.0, 20.0, 30.0]) == [1.0, 2.5, 2.5, 4.0]
    assert rank([5.0, 5.0, 5.0]) == [2.0, 2.0, 2.0]


# --- Mann-Whitney U ----------------------------------------------------------------


def test_u_matches_a_hand_computed_example() -> None:
    """a = [1,2,3], b = [4,5,6]: a is wholly below b, so U_a = 0."""
    u, p, method = mannwhitneyu([1, 2, 3], [4, 5, 6])
    assert u == 0.0
    assert method == "exact"
    # Exact two-sided p with n = 3 vs 3: 2 * 1/20 = 0.1.
    assert p == pytest.approx(0.1)


def test_the_exact_distribution_sums_to_the_number_of_assignments() -> None:
    """A direct check on the enumeration: C(6,3) = 20 ways to assign the ranks."""
    from experiments.stats import _u_distribution

    assert sum(_u_distribution(3, 3).values()) == math.comb(6, 3)
    assert sum(_u_distribution(10, 10).values()) == math.comb(20, 10)


def test_identical_samples_give_no_evidence() -> None:
    u, p, method = mannwhitneyu([1, 1, 1], [1, 1, 1])
    assert p == 1.0
    assert "tied" in method


def test_a_tied_sample_uses_the_corrected_approximation() -> None:
    """With ties the exact enumeration is not valid, and the method says so."""
    _, _, method = mannwhitneyu([1, 2, 2, 3], [2, 3, 3, 4])
    assert method == "normal approximation, tie-corrected"


def test_the_smallest_attainable_p_at_ten_versus_ten() -> None:
    """The preregistration's power claim (§4), recomputed rather than trusted.

    It states that with n = 10 vs 10 the smallest attainable two-sided p is about
    1.1e-5, which is what makes the strictest Holm threshold in the H2 family
    (0.05/10 = 0.005) attainable at all. If this ever changed, §4's power argument
    would be wrong.
    """
    _, p, method = mannwhitneyu(list(range(10)), list(range(100, 110)))
    assert method == "exact"
    assert p == pytest.approx(2 / math.comb(20, 10), rel=1e-9)
    assert p < 0.005 / 10


def test_both_orderings_give_the_same_p() -> None:
    a, b = [3, 1, 4, 1, 5, 9], [2, 6, 5, 3, 5, 8]
    assert mannwhitneyu(a, b)[1] == pytest.approx(mannwhitneyu(b, a)[1])


def test_an_empty_sample_is_refused() -> None:
    with pytest.raises(ValueError):
        mannwhitneyu([], [1, 2])


# --- A12 ---------------------------------------------------------------------------


def test_a12_is_one_when_every_value_is_larger() -> None:
    assert a12([4, 5, 6], [1, 2, 3]) == 1.0
    assert a12([1, 2, 3], [4, 5, 6]) == 0.0


def test_a12_is_a_half_for_identical_samples() -> None:
    assert a12([1, 2, 3], [1, 2, 3]) == 0.5


def test_a12_counts_a_tie_as_a_half() -> None:
    """One pair, exactly tied: the probability of exceeding is 0.5 by definition."""
    assert a12([2.0], [2.0]) == 0.5


def test_a12_equals_u_over_the_product_of_the_sizes() -> None:
    a, b = [1, 3, 5, 7], [2, 4, 6, 8]
    u, _, _ = mannwhitneyu(a, b)
    assert a12(a, b) == pytest.approx(u / (len(a) * len(b)))


# --- the three-way verdict (§2) ----------------------------------------------------


def test_a_median_in_the_wrong_direction_is_refuted_whatever_the_p_value() -> None:
    """§2: condition (a) failing means refuted, full stop -- no softer wording."""
    # `a` is clearly *worse* on a lower-is-better metric.
    c = compare("agents vs rules", [50, 60, 70, 80], [1, 2, 3, 4], lower_is_better=True)
    assert not c.favours_prediction
    assert c.verdict == "refuted"


def test_the_right_direction_without_significance_is_not_supported() -> None:
    """Never reported as a weaker positive claim (§2)."""
    c = compare("agents vs rules", [1, 2], [2, 3], lower_is_better=True)
    assert c.favours_prediction
    assert c.p >= ALPHA
    assert c.verdict == "not supported"


def test_a_clear_effect_in_the_predicted_direction_is_supported() -> None:
    c = compare(
        "agents vs rules",
        list(range(10)),
        list(range(100, 110)),
        lower_is_better=True,
    )
    assert c.verdict == "supported"
    assert c.effect == "large"
    assert c.a12 == 0.0  # every agent run below every baseline run


def test_a12_direction_is_read_against_the_metric_not_assumed() -> None:
    """The easiest thing in a results table to get backwards.

    On a lower-is-better metric the predicted direction gives A12 *below* 0.5. The
    same numbers on a higher-is-better metric must flip the verdict.
    """
    lower = compare("recovery", [1, 2, 3], [7, 8, 9], lower_is_better=True)
    higher = compare("pdr", [1, 2, 3], [7, 8, 9], lower_is_better=False)
    assert lower.a12 < 0.5 and lower.favours_prediction
    assert higher.a12 < 0.5 and not higher.favours_prediction
    assert higher.verdict == "refuted"


def test_the_effect_size_words_match_the_preregistered_thresholds() -> None:
    assert compare("x", [1, 1], [1, 1], lower_is_better=True).effect == "negligible"
    # Three of the four cross-pairs favour `a` ((2,1), (3,1), (3,2.5)), so A12 = 0.75,
    # which is at or beyond the 0.71 "large" threshold.
    large = compare("x", [2, 3], [1, 2.5], lower_is_better=False)
    assert large.a12 == pytest.approx(0.75)
    assert large.effect == "large"
    # Two of four favour `a`: A12 = 0.5 exactly, which is no effect at all.
    assert compare("x", [1, 2], [0, 3], lower_is_better=False).a12 == pytest.approx(0.5)


# --- Holm (§5) ---------------------------------------------------------------------


def test_holm_multiplies_the_smallest_p_by_the_family_size() -> None:
    family = [
        compare("a", list(range(10)), list(range(100, 110)), lower_is_better=True),
        compare("b", [1, 2], [2, 3], lower_is_better=True),
    ]
    corrected = holm(family)
    smallest = min(c.p for c in family)
    assert corrected[0].p_adjusted == pytest.approx(2 * smallest)
    assert corrected[0].name == "a" and corrected[1].name == "b"


def test_holm_is_monotone_and_capped_at_one() -> None:
    """A later comparison can never end up more significant than an earlier one."""
    family = [
        compare(f"c{i}", [1, 2, 3], [2, 3, 4 + i], lower_is_better=True)
        for i in range(4)
    ]
    corrected = holm(family)
    by_raw = sorted(corrected, key=lambda c: c.p)
    adjusted = [c.p_adjusted for c in by_raw]
    assert adjusted == sorted(adjusted)
    assert all(value is not None and value <= 1.0 for value in adjusted)


def test_holm_on_one_test_changes_nothing() -> None:
    """H1's family has a single test, so its adjusted p must equal its raw p."""
    only = compare("h1", list(range(10)), list(range(100, 110)), lower_is_better=True)
    corrected = holm([only])
    assert corrected[0].p_adjusted == pytest.approx(only.p)


def test_holm_of_an_empty_family_is_empty() -> None:
    assert holm([]) == []


def test_a_corrected_comparison_reports_the_adjusted_p_in_its_line() -> None:
    family = holm(
        [compare("h2", [1, 2, 3], [7, 8, 9], lower_is_better=True)] * 2
    )
    assert "Holm" in family[0].line()
    assert "A12" in family[0].line()
