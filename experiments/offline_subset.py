"""Freeze the stratified subset of the test set that every offline model is scored on.

    python -m experiments.offline_subset           # write results/dataset/offline_subset_v1.json

**This file is written and committed BEFORE any model is evaluated.** That is the whole
point: a subset chosen after seeing a model's score is not a sample, it is a result being
selected. The frozen file names every row by id, so "the offline subset" is one
reproducible set of rows rather than whatever a script happened to draw that day.

**It is not a deviation from the preregistration.** Amendment A11 never mentions an offline
test set: every confirmatory test in it -- H5, H6, H7 -- is judged on **simulation runs**
(schema-valid answer rate and local diagnosis accuracy over S2/S4/S6 x seeds 1-5). A11.4
mentions the dataset only as "a deliverable on its own, with a baseline table and a
datasheet". This subset feeds that **descriptive baseline table**, which is exploratory, and
no hypothesis is judged on it. Nothing in A11 requires the full test set for anything.

**Why a subset at all.** The test set is 2 595 rows. Five models will be scored on it --
untuned 0.5B / 1.5B / 3B, the LoRA-tuned 0.5B, and the pipeline-base 0.5B that controls for
the quantiser -- which is ~13 000 Ollama calls, roughly 29 hours on this laptop. That does
not fit before the deadline next to H5 and H6, which are the confirmatory work.

**The rule, fixed here:**

- **Size:** 300 rows (11.6 % of the test set).
- **Strata:** `cause` x `scenario` -- 13 non-empty strata in this test set.
- **Allocation:** proportional to stratum size, by largest remainder, with a **floor of 1**
  so no cause and no scenario can vanish from the table. (`mobility` has exactly one test
  row; the floor keeps it, and the datasheet already records that no accuracy figure for
  that class means anything.)
- **Seed:** 20261201, the same constant the dataset's own train shuffle uses.
- **Identity:** a row id is `{scenario}_s{seed}_t{t}_{node}` from its provenance. Verified
  unique across all 2 595 test rows.
- **Scope:** the SAME 300 rows for every model -- the three untuned sizes, the tuned 0.5B
  and the pipeline-base 0.5B. Per-model subsets would make the columns incomparable.

**Precision this buys, so the table is not over-read.** A proportion from n = 300 has a
Wilson 95 % half-width of at most about +/-5.6 points. Differences smaller than that are not
distinguishable here, and the baseline table says so.
"""

from __future__ import annotations

import collections
import hashlib
import json
import random
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "results" / "dataset" / "dataset_v1.jsonl"
STATS = ROOT / "results" / "dataset" / "dataset_v1_stats.json"
OUT = ROOT / "results" / "dataset" / "offline_subset_v1.json"

SUBSET_SIZE = 300
SUBSET_SEED = 20261201


def row_id(row: dict[str, Any]) -> str:
    """A stable id for a test row, from its provenance. Unique across the test split."""
    p = row["provenance"]
    return f"{p['scenario']}_s{p['seed']}_t{p['t']:g}_{p['node']}"


def allocate(sizes: dict[tuple[str, str], int], total: int) -> dict[tuple[str, str], int]:
    """Proportional allocation by largest remainder, with a floor of 1 per stratum.

    The floor matters more than the proportionality: without it the smallest strata --
    including `mobility`, which has one row -- would round to zero and silently disappear
    from a table that claims to cover every class.
    """
    grand = sum(sizes.values())
    if grand == 0:
        return {}
    exact = {k: total * n / grand for k, n in sizes.items()}
    take = {k: max(1, int(v)) for k, v in exact.items()}

    # Largest-remainder top-up (or trim) until the allocation sums to `total` exactly.
    remainder = sorted(sizes, key=lambda k: (exact[k] - int(exact[k]), sizes[k]), reverse=True)
    while sum(take.values()) < total:
        for key in remainder:
            if sum(take.values()) >= total:
                break
            if take[key] < sizes[key]:
                take[key] += 1
    while sum(take.values()) > total:
        for key in reversed(remainder):
            if sum(take.values()) <= total:
                break
            if take[key] > 1:
                take[key] -= 1
    return {k: min(v, sizes[k]) for k, v in take.items()}


def build() -> dict[str, Any]:
    rows = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines() if line]
    test = [r for r in rows if r["split"] == "test"]

    ids = [row_id(r) for r in test]
    if len(set(ids)) != len(ids):
        raise SystemExit("test-row ids are not unique; the subset rule cannot be frozen")

    by_stratum: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for row in test:
        by_stratum[(row["cause"], row["provenance"]["scenario"])].append(row)

    sizes = {k: len(v) for k, v in by_stratum.items()}
    take = allocate(sizes, SUBSET_SIZE)

    rng = random.Random(SUBSET_SEED)
    chosen: list[str] = []
    detail = []
    for key in sorted(by_stratum):
        pool = sorted(by_stratum[key], key=row_id)  # deterministic order before sampling
        picked = rng.sample(pool, take[key])
        picked_ids = sorted(row_id(r) for r in picked)
        chosen.extend(picked_ids)
        detail.append(
            {
                "cause": key[0],
                "scenario": key[1],
                "available": sizes[key],
                "selected": take[key],
            }
        )

    chosen.sort()
    digest = hashlib.sha256("\n".join(chosen).encode("utf-8")).hexdigest()

    dataset_sha = json.loads(STATS.read_text(encoding="utf-8"))["sha256"]
    return {
        "name": "offline_subset_v1",
        "frozen_at": "2026-12-01",
        "purpose": (
            "The rows every offline model is scored on: untuned 0.5B / 1.5B / 3B, the "
            "LoRA-tuned 0.5B, and the pipeline-base 0.5B. Descriptive baseline table only "
            "(A11.4); no hypothesis is judged on it."
        ),
        "dataset_sha256": dataset_sha,
        "rule": {
            "size": SUBSET_SIZE,
            "strata": "cause x scenario",
            "allocation": "proportional to stratum size, largest remainder, floor of 1",
            "seed": SUBSET_SEED,
            "row_id": "{scenario}_s{seed}_t{t}_{node}, from the row's provenance",
            "same_subset_for_every_model": True,
        },
        "test_rows_total": len(test),
        "strata_count": len(by_stratum),
        "selected_count": len(chosen),
        "row_ids_sha256": digest,
        "strata": sorted(detail, key=lambda d: (d["cause"], d["scenario"])),
        "row_ids": chosen,
    }


def main() -> int:
    frozen = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(frozen, indent=2) + "\n", encoding="utf-8")

    print(f"frozen subset: {frozen['selected_count']} of {frozen['test_rows_total']} test rows")
    print(f"  strata (cause x scenario): {frozen['strata_count']}")
    print(f"  row-id sha256: {frozen['row_ids_sha256']}")
    print(f"  dataset  sha256: {frozen['dataset_sha256'][:16]}...")
    print()
    print(f"  {'cause':14}{'scenario':>9}{'available':>11}{'selected':>10}")
    for entry in frozen["strata"]:
        print(
            f"  {entry['cause']:14}{entry['scenario']:>9}"
            f"{entry['available']:>11}{entry['selected']:>10}"
        )
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
