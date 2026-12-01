"""A11.1's mesh_partitioned, recovered from packet evidence for the centralised arms.

The subtlety worth testing is the one that makes the number mean what A11.1 says. A11.1
counts a partition only when a node has no route "while a route existed in the unfiltered
graph" -- a split caused by *blacklisting*, not by the fault physically removing a node.
A raw `no_route` count cannot tell those apart, and in S3 it fires in 10 of 10 runs for
every controller including `fixed`.

`fixed` applies no actions, so it filters no routes, so any `no_route` under `fixed` is the
scenario disconnecting a node. Using it as the control is what turns the observable into
A11.1's metric, and these tests pin that behaviour.
"""

from __future__ import annotations

import csv
from pathlib import Path

from experiments.partition_evidence import build_rows, no_route_after_fault

PACKET_COLUMNS = ["sent_at_s", "source", "destination", "delivered", "hops", "delay_s",
                  "drop_reason", "dropped_at"]


def packets(path: Path, drops: list[tuple[float, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PACKET_COLUMNS)
        writer.writeheader()
        for when, reason in drops:
            writer.writerow(
                {
                    "sent_at_s": f"{when}",
                    "source": "n11",
                    "destination": "n00",
                    "delivered": "0" if reason else "1",
                    "hops": "2",
                    "delay_s": "0.05",
                    "drop_reason": reason,
                    "dropped_at": "n11" if reason else "",
                }
            )


def test_only_no_route_drops_after_the_fault_are_counted(tmp_path) -> None:
    path = tmp_path / "4x4_grid_S4_agents_seed01_packets.csv"
    packets(
        path,
        [
            (50.0, "no_route"),    # before the fault: not counted
            (150.0, "link_loss"),  # a different reason: not counted
            (160.0, "no_route"),   # counted
            (170.0, "no_route"),   # counted
            (180.0, ""),           # delivered
        ],
    )
    assert no_route_after_fault(path) == 2


def test_a_cell_where_fixed_is_also_cut_off_is_structural_not_a_partition(tmp_path) -> None:
    """S3's real behaviour: the fault removes a node, and no controller caused it."""
    pk = tmp_path / "packets"
    pk.mkdir()
    packets(pk / "4x4_grid_S3_fixed_seed01_packets.csv", [(150.0, "no_route")])
    packets(pk / "4x4_grid_S3_agents_seed01_packets.csv", [(150.0, "no_route")])

    rows = {r["run_id"]: r for r in build_rows(pk, tmp_path / "absent")}
    agents = rows["4x4_grid_S3_agents_seed01"]
    assert agents["structural_cell"] == 1
    assert agents["mesh_partitioned"] == 0, "the scenario cut the node, not the controller"
    assert "fixed" in str(agents["evidence"])


def test_a_cell_where_only_the_controller_is_cut_off_is_a_partition(tmp_path) -> None:
    """The finding: without the validator, the agent's own blacklists split the mesh."""
    pk = tmp_path / "packets"
    pk.mkdir()
    packets(pk / "4x4_grid_S4_fixed_seed01_packets.csv", [(150.0, "")])
    packets(pk / "4x4_grid_S4_agents_no_validator_seed01_packets.csv", [(150.0, "no_route")])

    rows = {r["run_id"]: r for r in build_rows(pk, tmp_path / "absent")}
    ablated = rows["4x4_grid_S4_agents_no_validator_seed01"]
    assert ablated["structural_cell"] == 0
    assert ablated["mesh_partitioned"] == 1


def test_a_run_with_no_lost_routes_is_not_partitioned(tmp_path) -> None:
    pk = tmp_path / "packets"
    pk.mkdir()
    packets(pk / "4x4_grid_S4_agents_seed01_packets.csv", [(150.0, "link_loss")])
    rows = {r["run_id"]: r for r in build_rows(pk, tmp_path / "absent")}
    assert rows["4x4_grid_S4_agents_seed01"]["mesh_partitioned"] == 0


def test_a_measured_value_is_never_overridden(tmp_path) -> None:
    """The decentralised runner computes this directly; the sidecar must defer to it."""
    pk = tmp_path / "packets"
    pk.mkdir()
    runs = tmp_path / "runs"
    runs.mkdir()
    packets(pk / "4x4_grid_S4_agents_local_seed01_packets.csv", [(150.0, "no_route")])
    with (runs / "4x4_grid_S4_agents_local_seed01.csv").open(
        "w", newline="", encoding="utf-8"
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=["run_id", "mesh_partitioned"])
        writer.writeheader()
        writer.writerow({"run_id": "4x4_grid_S4_agents_local_seed01", "mesh_partitioned": "0"})

    ids = {r["run_id"] for r in build_rows(pk, runs)}
    assert "4x4_grid_S4_agents_local_seed01" not in ids


def test_the_join_fills_only_empty_cells() -> None:
    from experiments.analyze import apply_partition_evidence

    rows = [
        {"run_id": "a", "mesh_partitioned": ""},
        {"run_id": "b", "mesh_partitioned": "0"},
        {"run_id": "c"},
    ]
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "partition_evidence.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["run_id", "mesh_partitioned"])
            writer.writeheader()
            writer.writerows(
                [
                    {"run_id": "a", "mesh_partitioned": "1"},
                    {"run_id": "b", "mesh_partitioned": "1"},
                    {"run_id": "c", "mesh_partitioned": "1"},
                ]
            )
        assert apply_partition_evidence(rows, path) == 2
    assert rows[0]["mesh_partitioned"] == "1"
    assert rows[1]["mesh_partitioned"] == "0", "a measured value is never overwritten"
    assert rows[2]["mesh_partitioned"] == "1"
