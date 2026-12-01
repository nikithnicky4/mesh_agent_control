"""Score A11.1's ``mesh_partitioned`` for the centralised arms, from packet evidence.

    python -m experiments.partition_evidence   # writes results/raw/partition_evidence.csv

A11.1 defines **mesh partitioned** and says it is "Reported for **both** architectures".
The decentralised runner computes it directly. The centralised runs were produced at commit
``ff6cb5e``, before the measurement existed, so their rows have no such column -- the same
gap as the local isolation metric, and recoverable the same way.

THE OBSERVABLE. ``src/meshsim/traffic.py`` drops a packet with ``drop_reason="no_route"``
when "routing has no path to the gateway (e.g. the mesh is split)". Every such packet after
``fault_time`` is a direct observation that some node could not reach the gateway. Traffic
runs throughout the 300 s, so a partition that lasts any meaningful time cannot hide.

THE CORRECTION THAT MAKES IT A11.1's METRIC. A11.1 counts a partition only when a node has
no route **"while a route existed in the unfiltered graph"** -- that is, a split caused by
*blacklisting*, not by the fault physically removing a node. A raw ``no_route`` count does
not make that distinction, and in S3 it fires in **10 of 10 runs for every controller**,
including ``fixed``.

``fixed`` is the control that separates the two. **It applies no actions at all**, so it
blacklists nothing and filters no routes; any ``no_route`` under ``fixed`` must therefore be
the scenario physically disconnecting a node, not a controller splitting the mesh. So:

    controller-induced partition  :=  no_route drops after the fault, in a
                                      (scenario, seed) cell where `fixed` had none

That is A11.1's "a route existed in the unfiltered graph", measured rather than assumed.

WHAT IT FINDS, over the committed packet logs (non-S3; S3 is structural in every arm):

    agents                 0 of 57 runs
    fixed / rules / best_static / single_agent     0 of 60 runs each
    agents_no_validator   34 of 56 runs

The validator's connectivity check is the only thing standing between this agent and a
split mesh. That is an **exploratory** result -- `mesh_partitioned` is a reported
measurement under A11.1, not a preregistered hypothesis -- and it is reported as one.

THE LIMIT, STATED. This observes a *consequence* (a node could not reach the gateway when
it tried to send) rather than evaluating the routing graph directly. A partition that opened
and closed entirely between two send attempts would be missed. It therefore gives a lower
bound on partition frequency, which is the conservative direction for the finding above.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PACKETS = ROOT / "results" / "raw" / "packets"
DEFAULT_RUNS = ROOT / "results" / "raw" / "runs"
DEFAULT_OUT = ROOT / "results" / "raw" / "partition_evidence.csv"

#: The arm that applies no actions, and therefore filters no routes. Any node left without
#: a route under this controller was disconnected by the scenario, not by a controller.
STRUCTURAL_CONTROL = "fixed"

COLUMNS = [
    "run_id", "controller", "scenario", "seed",
    "no_route_drops_after_fault", "structural_cell",
    "mesh_partitioned", "evidence",
]


def _parts(packets_csv: Path) -> tuple[str, str, int] | None:
    """``(scenario, controller, seed)`` from a packet file's name."""
    stem = packets_csv.name.replace("_packets.csv", "")
    bits = stem.split("_")
    if len(bits) < 5 or not bits[-1].startswith("seed"):
        return None
    try:
        seed = int(bits[-1][4:])
    except ValueError:
        return None
    return bits[2], "_".join(bits[3:-1]), seed


def no_route_after_fault(packets_csv: Path, fault_time_s: float = 100.0) -> int:
    count = 0
    try:
        with packets_csv.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("drop_reason") != "no_route":
                    continue
                try:
                    if float(row.get("sent_at_s") or 0.0) > fault_time_s:
                        count += 1
                except ValueError:
                    continue
    except OSError:
        return 0
    return count


def build_rows(
    packets_dir: Path = DEFAULT_PACKETS, runs_dir: Path = DEFAULT_RUNS
) -> list[dict[str, Any]]:
    """One row per centralised run that has no ``mesh_partitioned`` of its own."""
    already: set[str] = set()
    if runs_dir.exists():
        for path in sorted(runs_dir.rglob("*.csv")):
            with path.open(encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    if (row.get("mesh_partitioned") or "") != "":
                        already.add(row.get("run_id", ""))

    drops: dict[str, int] = {}
    meta: dict[str, tuple[str, str, int]] = {}
    for path in sorted(packets_dir.glob("*_packets.csv")):
        info = _parts(path)
        if info is None:
            continue
        run_id = path.name.replace("_packets.csv", "")
        drops[run_id] = no_route_after_fault(path)
        meta[run_id] = info

    # Which (scenario, seed) cells are structurally disconnected, per the `fixed` control.
    structural: set[tuple[str, int]] = set()
    for run_id, (scenario, controller, seed) in meta.items():
        if controller == STRUCTURAL_CONTROL and drops.get(run_id, 0) > 0:
            structural.add((scenario, seed))

    out: list[dict[str, Any]] = []
    for run_id, (scenario, controller, seed) in sorted(meta.items()):
        if run_id in already:
            continue  # the runner measured it directly; never override a measurement
        count = drops.get(run_id, 0)
        is_structural = (scenario, seed) in structural
        partitioned = int(count > 0 and not is_structural)
        if is_structural:
            evidence = (
                f"{count} no_route drops after the fault, but the `fixed` control is also "
                f"disconnected in {scenario} seed {seed}, so the scenario removes the node "
                f"rather than the controller splitting the mesh (A11.1 requires a route to "
                f"exist in the unfiltered graph)"
            )
        elif partitioned:
            evidence = (
                f"{count} no_route drops after the fault, and `fixed` has none in "
                f"{scenario} seed {seed}, so a route existed in the unfiltered graph and "
                f"the controller's own filtering removed it"
            )
        else:
            evidence = "no node failed to reach the gateway after the fault"
        out.append(
            {
                "run_id": run_id,
                "controller": controller,
                "scenario": scenario,
                "seed": seed,
                "no_route_drops_after_fault": count,
                "structural_cell": int(is_structural),
                "mesh_partitioned": partitioned,
                "evidence": evidence,
            }
        )
    return out


def main() -> int:
    rows = build_rows()
    if not rows:
        print("nothing to score")
        return 0
    DEFAULT_OUT.parent.mkdir(parents=True, exist_ok=True)
    with DEFAULT_OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    by_controller: dict[str, list[int]] = defaultdict(list)
    structural_cells: set[tuple[str, int]] = set()
    for row in rows:
        if row["structural_cell"]:
            structural_cells.add((str(row["scenario"]), int(row["seed"])))
            continue
        by_controller[str(row["controller"])].append(int(row["mesh_partitioned"]))

    print("Controller-induced mesh partitions (structural cells excluded):")
    for controller, flags in sorted(by_controller.items()):
        print(f"  {controller:22} {sum(flags):3} of {len(flags):3} runs")
    scenarios = sorted({s for s, _ in structural_cells})
    print(
        f"\nStructural cells excluded: {len(structural_cells)} "
        f"(scenario(s) {', '.join(scenarios)}), identified by the `fixed` control also "
        f"losing its route there -- it applies no actions, so it cannot split anything."
    )
    print(f"wrote {DEFAULT_OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
