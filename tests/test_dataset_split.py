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

import json
import random
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from experiments.build_dataset import TEST_SEEDS, TRAIN_SHUFFLE_SEED, Example

DATASET = (
    Path(__file__).resolve().parent.parent / "results" / "dataset" / "dataset_v1.jsonl"
)


def _rows() -> list[dict[str, Any]]:
    """The committed dataset, which is what the models were trained and scored on.

    Skipped rather than failed when absent: the file is generated, and a checkout without
    it should not look like a broken split.
    """
    if not DATASET.is_file():
        pytest.skip("results/dataset/dataset_v1.jsonl has not been generated")
    return [json.loads(line) for line in DATASET.open(encoding="utf-8") if line.strip()]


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

def test_the_split_is_by_seed_so_no_run_straddles_it() -> None:
    """The leakage question, pinned: a row split would put adjacent time samples from the
    SAME run on both sides, and the offline score would be meaningless (plan 6.3 rule 5).

    Asserted on the committed dataset, not on the generator, because what matters is the
    file the models were actually trained and scored on.
    """
    rows = _rows()
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    assert train and test

    train_seeds = {r["provenance"]["seed"] for r in train}
    test_seeds = {r["provenance"]["seed"] for r in test}
    assert not (train_seeds & test_seeds), f"seeds on both sides: {train_seeds & test_seeds}"

    # Stronger: no (seed, scenario, node) is shared, so no node's trajectory straddles it.
    def cell(row):
        p = row["provenance"]
        return (p["seed"], p["scenario"], p["node"])

    shared = {cell(r) for r in test} & {cell(r) for r in train}
    assert not shared, f"{len(shared)} (seed, scenario, node) cells on both sides"


def test_generation_seeds_are_disjoint_from_every_evaluation_seed() -> None:
    """The dataset must share no seed with H5/H6/H7, or the mesh runs leak into training."""
    rows = _rows()
    dataset_seeds = {r["provenance"]["seed"] for r in rows}
    evaluation_seeds = set(range(1, 11))  # H5 uses 1-10, H6/H7 use 1-5
    assert not (dataset_seeds & evaluation_seeds)


def test_the_cheatsheet_does_not_claim_the_offline_score_rules_out_overfitting() -> None:
    """A seed-disjoint split rules out memorising training ROWS. It does not rule out
    overfitting to the DISTRIBUTION: same simulator, topology, scenarios and oracle, with
    nearest-train token Jaccard ~0.91 for essentially every row. The cheat sheet is read
    aloud in a seminar, so the distinction has to be on it.

    Read from `docs/upload-final/`, the frozen submitted package, which is the copy of
    the sheet that is part of the record. The working copy lives outside the repository.
    """
    sheet = (
        Path(__file__).resolve().parent.parent
        / "docs" / "upload-final" / "results-discussion-cheatsheet.md"
    ).read_text(encoding="utf-8")
    assert "in-distribution accuracy on unseen runs" in sheet
    flat = " ".join(sheet.split())
    assert "overfitting to the distribution is NOT excluded" in flat
    # The withdrawn phrasing may appear only as the thing NOT to say.
    for line in sheet.splitlines():
        if "rules out overfitting" in line:
            assert "NOT" in line, f"unqualified claim back on the cheat sheet: {line!r}"

