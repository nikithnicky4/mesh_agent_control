"""The statistics the preregistration fixes: Mann-Whitney U, A12, Holm, descriptives.

Written by hand, with no SciPy
------------------------------
Not to avoid the dependency, but because §5 of the preregistration names exactly four
procedures and every one of them has to be defensible in the paper by its definition
rather than by a library's defaults. The two that matter:

*Ties.* Recovery time is **censored** -- a run that never recovers is recorded at the
maximum, so censored runs are all tied at one value, and the negative control produces
heavy ties near zero. A rank test is only valid on such data if it uses mid-ranks and
the tie-corrected variance, and if the normal approximation it falls back on is stated.
A default that silently used the uncorrected variance would report p-values that are
too small exactly where our data is most tied.

*Direction.* A12 is reported for every test (§5), and its direction has to be fixed in
one place: here, ``a12(a, b)`` is the probability that a random draw from ``a`` exceeds
a random draw from ``b``, ties counting a half. For a metric where lower is better --
recovery time, time to isolate -- a *hypothesis* in the predicted direction therefore
has A12 **below** 0.5, which is the single easiest thing to get backwards in a results
table, so :func:`compare` takes ``lower_is_better`` and reports both the raw A12 and
whether it favours the prediction.

Exact or approximate
--------------------
For the sample sizes of this study (n = 10 vs 10, n = 5 vs 5) the exact null
distribution of U is cheap to enumerate, and it is the only honest choice with so many
ties and so few points: the normal approximation is poor at n = 5. :func:`mannwhitneyu`
therefore enumerates exactly when there are no ties and both samples are small, and
otherwise uses the tie-corrected normal approximation with a continuity correction.
Which one was used is part of the result, not an implementation detail, so it is
returned in the ``method`` field and belongs in the paper.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations

#: Vargha-Delaney thresholds (preregistration §5). A12 at or beyond these counts as
#: an effect of that size; symmetric below 0.5.
A12_SMALL = 0.56
A12_MEDIUM = 0.64
A12_LARGE = 0.71

#: Above this many observations per group the exact enumeration is skipped.
EXACT_MAX_N = 12

ALPHA = 0.05


@dataclass(frozen=True)
class Descriptives:
    """Median, range and IQR -- the headline numbers of every table (§5)."""

    n: int
    median: float
    minimum: float
    maximum: float
    q1: float
    q3: float

    @property
    def iqr(self) -> float:
        return self.q3 - self.q1

    def __str__(self) -> str:
        return (
            f"median {self.median:g} "
            f"(range {self.minimum:g}-{self.maximum:g}, IQR {self.iqr:g})"
        )


@dataclass(frozen=True)
class Comparison:
    """One preregistered comparison: a test, an effect size and a verdict."""

    name: str
    a: Descriptives
    b: Descriptives
    u: float
    p: float
    method: str
    a12: float
    lower_is_better: bool
    #: Filled in by :func:`holm` once the whole family is known.
    p_adjusted: float | None = None
    #: Whether equal medians satisfy the prediction. Default ``False`` -- every
    #: comparison in H1-H4 is a strict directional claim and none passes this, so their
    #: verdicts are bit-identical with or without this field.
    #:
    #: It exists for amendment A11's **H5c**, whose prediction is that the local arm has
    #: "false accusations **not higher**" than the centralised arm, and which A11 refutes
    #: only "if median false accusations is **higher** for local". Under the strict
    #: reading two equal medians would read as *refuted*, which is the opposite of what
    #: A11 says. The looser direction is used only where the preregistration's own
    #: wording is "not higher" rather than "lower".
    tie_satisfies_prediction: bool = False

    @property
    def effect(self) -> str:
        """The effect size as a word, from the thresholds in §5."""
        distance = abs(self.a12 - 0.5)
        if distance >= A12_LARGE - 0.5:
            return "large"
        if distance >= A12_MEDIUM - 0.5:
            return "medium"
        if distance >= A12_SMALL - 0.5:
            return "small"
        return "negligible"

    @property
    def favours_prediction(self) -> bool:
        """Whether the medians point the way the hypothesis predicted.

        ``tie_satisfies_prediction`` turns the strict comparison into a non-strict one,
        for a prediction phrased as "not higher" rather than "lower". See the field.
        """
        if self.lower_is_better:
            return (
                self.a.median <= self.b.median
                if self.tie_satisfies_prediction
                else self.a.median < self.b.median
            )
        return (
            self.a.median >= self.b.median
            if self.tie_satisfies_prediction
            else self.a.median > self.b.median
        )

    @property
    def verdict(self) -> str:
        """The three-way reading §2 prescribes, in the words it prescribes.

        *refuted* if the median is not in the predicted direction; *not supported* if
        it is but the test or the effect size fails; *supported* only when all three
        conditions hold. There is deliberately no fourth, softer word.
        """
        if not self.favours_prediction:
            return "refuted"
        p = self.p if self.p_adjusted is None else self.p_adjusted
        if p >= ALPHA or self.effect == "negligible":
            return "not supported"
        return "supported"

    def line(self) -> str:
        p = self.p if self.p_adjusted is None else self.p_adjusted
        tail = "" if self.p_adjusted is None else " (Holm)"
        return (
            f"{self.name}: {self.a} vs {self.b}; "
            f"U={self.u:g}, p={p:.4g}{tail} [{self.method}], "
            f"A12={self.a12:.3f} ({self.effect}) -> {self.verdict}"
        )


def describe(values: Iterable[float]) -> Descriptives:
    """Median, min, max and quartiles of one sample."""
    data = sorted(float(value) for value in values)
    if not data:
        raise ValueError("no observations to describe")
    return Descriptives(
        n=len(data),
        median=_quantile(data, 0.5),
        minimum=data[0],
        maximum=data[-1],
        q1=_quantile(data, 0.25),
        q3=_quantile(data, 0.75),
    )


def _quantile(sorted_data: Sequence[float], q: float) -> float:
    """Linear interpolation between order statistics (the common "type 7" rule)."""
    if len(sorted_data) == 1:
        return sorted_data[0]
    position = (len(sorted_data) - 1) * q
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return sorted_data[low]
    return sorted_data[low] + (position - low) * (sorted_data[high] - sorted_data[low])


def rank(values: Sequence[float]) -> list[float]:
    """Mid-ranks: tied observations all receive the mean of the ranks they span.

    Required rather than cosmetic. Censored runs are tied at the maximum by
    construction, and a rank test that broke those ties arbitrarily would turn the
    order in which runs happened to be written into evidence.
    """
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    position = 0
    while position < len(order):
        end = position
        while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
            end += 1
        mid = (position + end) / 2.0 + 1.0  # ranks are 1-based
        for index in order[position : end + 1]:
            ranks[index] = mid
        position = end + 1
    return ranks


def mannwhitneyu(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, str]:
    """Two-sided Mann-Whitney U: ``(U, p, method)``.

    ``U`` is reported for the first sample. Exact when both samples are small and no
    value is tied across them; otherwise the tie-corrected normal approximation.
    """
    if not a or not b:
        raise ValueError("both samples need at least one observation")
    n_a, n_b = len(a), len(b)
    pooled = list(a) + list(b)
    ranks = rank(pooled)
    rank_sum_a = sum(ranks[:n_a])
    u_a = rank_sum_a - n_a * (n_a + 1) / 2.0

    tied = len(set(pooled)) < len(pooled)
    if not tied and n_a <= EXACT_MAX_N and n_b <= EXACT_MAX_N:
        return u_a, _exact_p(u_a, n_a, n_b), "exact"

    mean_u = n_a * n_b / 2.0
    tie_term = sum(count**3 - count for count in _counts(pooled).values())
    total = n_a + n_b
    variance = (n_a * n_b / 12.0) * (
        (total + 1) - tie_term / (total * (total - 1)) if total > 1 else 0.0
    )
    if variance <= 0:
        # Every observation identical: there is nothing to detect.
        return u_a, 1.0, "degenerate (all values tied)"
    # Continuity correction: U is discrete, the normal curve is not.
    z = (abs(u_a - mean_u) - 0.5) / math.sqrt(variance)
    z = max(z, 0.0)
    p = 2.0 * (1.0 - _normal_cdf(z))
    return u_a, min(1.0, p), "normal approximation, tie-corrected"


def _counts(values: Sequence[float]) -> dict[float, int]:
    out: dict[float, int] = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return out


def _exact_p(u: float, n_a: int, n_b: int) -> float:
    """Two-sided exact p from the null distribution of U (no ties).

    Under the null every assignment of ranks to the two samples is equally likely, so
    the distribution of U is counted by enumerating which ranks fall in the smaller
    sample. Symmetric, so the two-sided p is twice the smaller tail, capped at 1.
    """
    distribution = _u_distribution(n_a, n_b)
    total = sum(distribution.values())
    at_or_below = sum(count for value, count in distribution.items() if value <= u)
    at_or_above = sum(count for value, count in distribution.items() if value >= u)
    return min(1.0, 2.0 * min(at_or_below, at_or_above) / total)


@lru_cache(maxsize=256)
def _u_distribution(n_a: int, n_b: int) -> dict[float, int]:
    """How many of the rank assignments give each value of U."""
    ranks = range(1, n_a + n_b + 1)
    out: dict[float, int] = {}
    offset = n_a * (n_a + 1) / 2.0
    for chosen in combinations(ranks, n_a):
        u = sum(chosen) - offset
        out[u] = out.get(u, 0) + 1
    return out


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def a12(a: Sequence[float], b: Sequence[float]) -> float:
    """Vargha-Delaney A12: P(a > b) + 0.5 * P(a == b).

    Computed from the rank sum, which is the standard identity and keeps it consistent
    with the U statistic above: ``A12 = U / (n_a * n_b)``.
    """
    n_a, n_b = len(a), len(b)
    pooled = list(a) + list(b)
    ranks = rank(pooled)
    rank_sum_a = sum(ranks[:n_a])
    return (rank_sum_a - n_a * (n_a + 1) / 2.0) / (n_a * n_b)


def compare(
    name: str,
    a: Sequence[float],
    b: Sequence[float],
    *,
    lower_is_better: bool,
    tie_satisfies_prediction: bool = False,
) -> Comparison:
    """One comparison, with every number §5 requires next to it."""
    u, p, method = mannwhitneyu(a, b)
    return Comparison(
        name=name,
        a=describe(a),
        b=describe(b),
        u=u,
        p=p,
        method=method,
        a12=a12(a, b),
        lower_is_better=lower_is_better,
        tie_satisfies_prediction=tie_satisfies_prediction,
    )


def holm(comparisons: Sequence[Comparison]) -> list[Comparison]:
    """Holm correction *within one hypothesis family* (§5), returned in the input order.

    Holm sorts the p-values, multiplies the smallest by m, the next by m-1, and so on,
    then enforces monotonicity so that a later comparison can never end up with a
    smaller adjusted p than an earlier one. The families are fixed by the
    preregistration (H1: 1 test, H2: 10, H3: 2, H4: 2) and are never pooled across
    hypotheses, so this is called once per family.
    """
    if not comparisons:
        return []
    order = sorted(range(len(comparisons)), key=lambda i: comparisons[i].p)
    m = len(comparisons)
    adjusted: list[float] = [0.0] * m
    running = 0.0
    for position, index in enumerate(order):
        value = (m - position) * comparisons[index].p
        running = max(running, min(1.0, value))
        adjusted[index] = running
    # `replace` rather than rebuilding field by field: this dropped
    # `tie_satisfies_prediction` when that field was added, which silently turned H5c's
    # preregistered "not higher" back into a strict "lower" *after* Holm ran -- so equal
    # medians would have read as refuted, the exact error the field exists to prevent.
    # Caught by a test. Any field added later now survives by construction.
    return [
        replace(c, p_adjusted=adjusted[index])
        for index, c in enumerate(comparisons)
    ]
