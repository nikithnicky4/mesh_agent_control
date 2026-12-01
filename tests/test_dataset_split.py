"""The frozen subset rule for the fine-tuning dataset.

These tests exist because of a bias that is easy to ship and hard to see. The dataset
rows leave ``balance()`` sorted by (scenario, seed, t, node). The exploratory data-size
curve trains on 200 and 1 000 examples, and a plain ``train[:200]`` over that order would
take S1 and S2 at the lowest seeds and nothing else -- so the curve would measure which
scenarios a prefix happened to contain rather than how much data the model needs.

The fix is a shuffle with a recorded seed, applied once, inside the generator, so that the
subsets belong to the frozen hashed dataset and not to whichever library version the
training notebook happened to have.
"""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

from experiments.build_dataset import TEST_SEEDS, TRAIN_SHUFFLE_SEED, Example


def _example(scenario: str, seed: int, node: str, t: float) -> Example:
    return Example(
        system="sys",
        user=f"{scenario}/{seed}/{node}",
        answer={"cause": "healthy", "action": {"kind": "no_action", "target": "self"}},
        observation={"node": node},
        cause="healthy",
        rule="r",
        provenance={"scenario": scenario, "seed": seed, "node": node, "t": t},
    )


def _sorted_corpus() -> list[Example]:
    """The order rows actually arrive in: sorted by scenario, then seed."""
    out = []
    for scenario in ("S1", "S2", "S3", "S4", "S5", "S6"):
        for seed in range(11, 31):
            for node in ("n00", "n01", "n02"):
                out.append(_example(scenario, seed, node, 100.0))
    return out


def _split(corpus: list[Example]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The generator's split-then-shuffle, as ``main`` performs it."""
    train = [e for e in corpus if e.provenance["seed"] not in TEST_SEEDS]
    test = [e for e in corpus if e.provenance["seed"] in TEST_SEEDS]
    random.Random(TRAIN_SHUFFLE_SEED).shuffle(train)
    return (
        [e.as_row("train", rank) for rank, e in enumerate(train)],
        [e.as_row("test") for e in test],
    )


def test_the_unshuffled_prefix_would_have_been_badly_biased() -> None:
    """The reason the shuffle exists, asserted rather than claimed.

    The sorted order groups all of a scenario's rows together, so a prefix is a
    *contiguous block of scenarios* and the later ones are absent entirely. The
    assertion is on that structure, not on an exact count, because the real corpus has
    many more rows per scenario than this fixture does.
    """
    train = [e for e in _sorted_corpus() if e.provenance["seed"] not in TEST_SEEDS]
    unshuffled = {e.provenance["scenario"] for e in train[:200]}
    everything = {e.provenance["scenario"] for e in train}
    assert unshuffled < everything, (unshuffled, everything)
    assert "S6" not in unshuffled

    shuffled = list(train)
    random.Random(TRAIN_SHUFFLE_SEED).shuffle(shuffled)
    assert {e.provenance["scenario"] for e in shuffled[:200]} == everything


def test_a_shuffled_prefix_covers_every_scenario() -> None:
    train, _ = _split(_sorted_corpus())
    assert {r["provenance"]["scenario"] for r in train[:200]} == {
        "S1", "S2", "S3", "S4", "S5", "S6",
    }


def test_subset_rank_is_a_dense_range_over_the_train_split() -> None:
    train, _ = _split(_sorted_corpus())
    assert [r["subset_rank"] for r in train] == list(range(len(train)))


def test_the_shuffle_is_the_same_every_time() -> None:
    """A fixed seed, so "the 200-example subset" names one reproducible set of rows."""
    first, _ = _split(_sorted_corpus())
    second, _ = _split(_sorted_corpus())
    assert [r["user"] for r in first] == [r["user"] for r in second]


def test_the_shuffle_never_moves_a_row_across_the_split() -> None:
    """Split by seed happens BEFORE the shuffle, so leakage is structurally impossible."""
    train, test = _split(_sorted_corpus())
    assert {r["provenance"]["seed"] for r in train}.isdisjoint(TEST_SEEDS)
    assert {r["provenance"]["seed"] for r in test} <= set(TEST_SEEDS)


def test_test_rows_have_no_subset_rank_because_the_test_set_is_used_whole() -> None:
    _, test = _split(_sorted_corpus())
    assert all(r["subset_rank"] is None for r in test)
