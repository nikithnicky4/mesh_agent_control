"""Tests for the local observation builder.

The point of these is the locality rule of plan section 4.2. The decentralised claim
is that a node decides on what it could physically have seen, so "nothing two hops
away leaked in" is asserted here against a real 16-node snapshot, not assumed.
"""

from __future__ import annotations

import json

import pytest

from agents.local_observation import (
    build_local_view,
    is_my_traffic_failing,
    my_neighbour_ids,
    visible_node_ids,
    wake_set,
)
from agents.tools import MeshTelemetry
from meshsim.scenarios import get_scenario
from meshsim.simulation import SimConfig, Simulation

SEED = 1


@pytest.fixture
def telemetry() -> MeshTelemetry:
    """A healthy 16-node mesh, advanced far enough that the TQ window is full.

    N0 is the no-fault negative-control scenario, so nothing is broken unless a test
    breaks it on purpose.
    """
    scenario = get_scenario("N0")
    simulation = Simulation(
        scenario.build(), SimConfig(duration_s=60.0, seed=SEED),
        scenario.scheduled_events(),
    )
    simulation.run()
    return MeshTelemetry.from_simulation(simulation)


@pytest.fixture
def snapshot(telemetry: MeshTelemetry) -> dict:
    return telemetry.snapshot()


# --- the locality rule (section 4.2) ---------------------------------------------


def test_a_local_view_mentions_no_node_beyond_what_section_4_2_allows(
    snapshot: dict,
) -> None:
    """The whole architectural claim, asserted for every node in the mesh."""
    by_id = {entry["node"]: entry for entry in snapshot["nodes"]}
    for me in by_id:
        view = build_local_view(snapshot, me)
        allowed = {me, snapshot["gateway"]}
        allowed |= {n["id"] for n in by_id[me]["neighbours"]}
        own_path = (by_id[me].get("route_to_gateway") or {}).get("path") or []
        allowed |= set(own_path)  # my own probes run along my own route
        leaked = visible_node_ids(view) - allowed
        assert not leaked, f"{me} can see {sorted(leaked)}, which it must not"


def test_a_local_view_carries_no_other_nodes_probes(snapshot: dict) -> None:
    for me in (entry["node"] for entry in snapshot["nodes"]):
        view = build_local_view(snapshot, me)
        assert all(p["path"][0] == me for p in view["my_probes"] if p["path"])


def test_a_local_view_has_no_mesh_wide_fields(snapshot: dict) -> None:
    """No pooled delivery ratio, no node list, no topology, no probe totals."""
    view = build_local_view(snapshot, "n11")
    text = json.dumps(view)
    for forbidden in (
        "nodes_without_route",
        "probe_packets_sent_total",
        "recent_pdr",
        "baseline_pdr",
    ):
        assert forbidden not in text
    assert "nodes" not in view


def test_the_local_view_is_much_smaller_than_the_shared_snapshot(snapshot: dict) -> None:
    """Section 7's 4.4x prompt reduction is a property of this projection."""
    view = build_local_view(snapshot, "n11")
    assert len(json.dumps(view)) < len(json.dumps(snapshot)) / 3


# --- the trust boundary ----------------------------------------------------------


def test_measured_and_claimed_fields_are_named_differently(snapshot: dict) -> None:
    view = build_local_view(snapshot, "n11")
    for neighbour in view["neighbours"]:
        assert "my_tq_to_them" in neighbour  # measured here
        assert "they_advertise_path_tq" in neighbour  # claimed by them
        assert "they_advertise_hops" in neighbour


def test_an_unknown_node_raises_rather_than_returning_an_empty_view(
    snapshot: dict,
) -> None:
    with pytest.raises(KeyError):
        build_local_view(snapshot, "n99")


# --- content ---------------------------------------------------------------------


def test_the_view_reports_my_own_next_hop_and_path_quality(snapshot: dict) -> None:
    view = build_local_view(snapshot, "n11")
    assert view["me"] == "n11"
    assert view["my_next_hop"] in my_neighbour_ids(view)
    assert 0.0 < view["my_path_tq"] <= 1.0
    assert view["gateway"] == "n00"


def test_the_gateway_has_no_next_hop_and_no_probes_of_its_own(snapshot: dict) -> None:
    view = build_local_view(snapshot, "n00")
    assert view["my_next_hop"] is None
    assert view["my_probes"] == []


def test_a_local_blacklist_is_shown_back_to_the_node(snapshot: dict) -> None:
    view = build_local_view(snapshot, "n11", local_blacklist=["n10"])
    assert view["my_blacklist"] == ["n10"]


# --- the wake trigger (section 4.1) ----------------------------------------------


def test_a_healthy_mesh_wakes_nobody(snapshot: dict) -> None:
    assert wake_set(snapshot) == []


def test_the_gateway_never_wakes(snapshot: dict) -> None:
    view = build_local_view(snapshot, "n00")
    assert is_my_traffic_failing(view) is False


def test_a_node_wakes_only_on_its_own_failing_probes(snapshot: dict) -> None:
    """n11's probes fail; n11 wakes and the untouched nodes do not."""
    broken = json.loads(json.dumps(snapshot))
    for probe in broken["probes"]:
        if probe["src"] == "n11":
            probe["delivered"] = 0
            probe["delivery_ratio"] = 0.0
    assert wake_set(broken) == ["n11"]


def test_partial_loss_above_the_threshold_does_not_wake_a_node(snapshot: dict) -> None:
    """A grayhole at 40 % loss leaves one node above the calibrated threshold.

    This is the documented limitation of a purely local trigger, not an accident:
    0.6 > WAKE_DELIVERY_RATIO, so this node stays asleep. Plan section 4.4 predicted
    it and it is why the D-gossip arm exists.
    """
    broken = json.loads(json.dumps(snapshot))
    for probe in broken["probes"]:
        if probe["src"] == "n11":
            probe["probes_sent"], probe["delivered"] = 5, 3
    assert "n11" not in wake_set(broken)


def test_the_threshold_wakes_nobody_on_the_negative_control() -> None:
    """The calibration itself, asserted: N0 has no fault, so nobody may wake.

    Seeds 1-5, the same 75 node-observations WAKE_DELIVERY_RATIO was calibrated on.
    If a future change to the link model raises the healthy loss rate, this fails and
    the threshold must be recalibrated rather than quietly drifting.
    """
    from meshsim.scenarios import get_scenario
    from meshsim.simulation import SimConfig, Simulation

    for seed in range(1, 6):
        scenario = get_scenario("N0")
        simulation = Simulation(
            scenario.build(), SimConfig(duration_s=300.0, seed=seed),
            scenario.scheduled_events(),
        )
        simulation.run()
        snapshot = MeshTelemetry.from_simulation(simulation).snapshot()
        assert wake_set(snapshot) == [], f"N0 seed {seed} woke a node"


def test_several_nodes_can_wake_in_the_same_round(snapshot: dict) -> None:
    broken = json.loads(json.dumps(snapshot))
    failing = {"n11", "n22", "n33"}
    for probe in broken["probes"]:
        if probe["src"] in failing:
            probe["delivered"] = 0
    assert set(wake_set(broken)) == failing
