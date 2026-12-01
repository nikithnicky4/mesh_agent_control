"""The frozen offline subset: the rows every model is scored on.

The property that matters is that the subset was fixed BEFORE any model saw it and cannot
drift afterwards. A subset chosen or redrawn after seeing a score is not a sample, it is a
result being selected, so these tests pin determinism, coverage and the committed file.
"""

from __future__ import annotations

import json
from pathlib import Path

from experiments.offline_subset import OUT, SUBSET_SEED, SUBSET_SIZE, allocate, build

FROZEN = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else None


def test_allocation_hits_the_requested_size_exactly() -> None:
    sizes = {("a", "S1"): 100, ("b", "S2"): 50, ("c", "S3"): 1}
    take = allocate(sizes, 30)
    assert sum(take.values()) == 30


def test_allocation_never_drops_a_stratum_to_zero() -> None:
    """`mobility` has one test row. Without the floor it rounds away and the table lies."""
    sizes = {("big", "S1"): 2000, ("tiny", "S3"): 1}
    take = allocate(sizes, 50)
    assert take[("tiny", "S3")] >= 1


def test_allocation_never_asks_for_more_rows_than_exist() -> None:
    sizes = {("a", "S1"): 3, ("b", "S2"): 2}
    take = allocate(sizes, 5)
    assert take[("a", "S1")] <= 3 and take[("b", "S2")] <= 2


def test_the_subset_is_deterministic() -> None:
    """Same seed, same dataset, same rows -- or "the offline subset" names nothing."""
    first = build()
    second = build()
    assert first["row_ids"] == second["row_ids"]
    assert first["row_ids_sha256"] == second["row_ids_sha256"]


def test_the_committed_file_matches_what_the_rule_produces() -> None:
    """Guards the file against hand-editing, and the rule against silent drift."""
    assert FROZEN is not None, "offline_subset_v1.json has not been frozen yet"
    rebuilt = build()
    assert FROZEN["row_ids_sha256"] == rebuilt["row_ids_sha256"]
    assert FROZEN["row_ids"] == rebuilt["row_ids"]


def test_the_frozen_subset_is_the_declared_size_and_has_no_duplicates() -> None:
    assert FROZEN is not None
    assert FROZEN["selected_count"] == SUBSET_SIZE == len(FROZEN["row_ids"])
    assert len(set(FROZEN["row_ids"])) == SUBSET_SIZE


def test_every_cause_and_every_scenario_survives_into_the_subset() -> None:
    assert FROZEN is not None
    causes = {s["cause"] for s in FROZEN["strata"] if s["selected"] > 0}
    scenarios = {s["scenario"] for s in FROZEN["strata"] if s["selected"] > 0}
    assert causes == {"blackhole", "grayhole", "healthy", "interference", "mobility"}
    assert scenarios == {"S1", "S2", "S3", "S4", "S5", "S6", "N0"}


def test_the_subset_is_pinned_to_one_dataset() -> None:
    """A subset of a different dataset is a different subset, even at the same size."""
    assert FROZEN is not None
    stats = json.loads(
        (Path(OUT).parent / "dataset_v1_stats.json").read_text(encoding="utf-8")
    )
    assert FROZEN["dataset_sha256"] == stats["sha256"]


def test_the_rule_records_the_seed_and_the_strata_definition() -> None:
    assert FROZEN is not None
    assert FROZEN["rule"]["seed"] == SUBSET_SEED
    assert FROZEN["rule"]["strata"] == "cause x scenario"
    assert FROZEN["rule"]["same_subset_for_every_model"] is True


def test_selected_never_exceeds_available_in_any_stratum() -> None:
    assert FROZEN is not None
    for entry in FROZEN["strata"]:
        assert entry["selected"] <= entry["available"], entry
