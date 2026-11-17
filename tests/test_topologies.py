"""Tests for the secondary topologies and for re-aiming a fault by role (§4).

The secondary runs generalise the result to other meshes. That only means anything if
the *same fault* is injected: a scenario re-aimed at a node that happens to share a
name, or an interference zone centred outside the mesh, would produce runs that are
scored as S4 or S2 while containing something else entirely. Every test here checks
that the fault survives the move.
"""

from __future__ import annotations

import pytest

from meshsim.network import (
    RANDOM_AREA_M,
    grid_topology,
    random_topology,
)
from meshsim.scenarios import (
    FAULT_SCENARIO_IDS,
    FAULT_TIME_S,
    TOPOLOGIES,
    busiest_gateway_neighbour,
    get_scenario,
    scenario_on,
)

SECONDARY = ("3x3_grid", "5x5_grid", "16_random")


# --- the random layout -------------------------------------------------------------


def test_the_random_layout_is_fixed_once_and_for_all() -> None:
    """A layout that varied with the run seed would compare meshes, not controllers."""
    first, second = random_topology(16), random_topology(16)
    assert [first.node(i).position for i in first.node_ids()] == [
        second.node(i).position for i in second.node_ids()
    ]
    assert first.gateway_id == second.gateway_id


def test_the_random_layout_is_connected_with_nobody_stranded() -> None:
    """Half a mesh with no path to the gateway would hide every fault behind it."""
    network = random_topology(16)
    assert network.is_connected()
    assert network.isolated_nodes() == []


def test_the_random_layout_matches_the_grids_density() -> None:
    """Otherwise the secondary run measures density, not randomness.

    16 random points in the grid's own 240 m square average 6.6 neighbours against the
    grid's 3.0 -- twice the alternative paths, i.e. an easier mesh. The area was chosen
    by measurement to bring the mean degree back to about 3.
    """
    grid = grid_topology(4, 4)
    random_mesh = random_topology(16)
    mean = lambda net: sum(  # noqa: E731 - a one-line helper reads better here
        len(net.neighbors(i)) for i in net.node_ids()
    ) / len(net.node_ids())
    assert mean(grid) == pytest.approx(3.0)
    assert abs(mean(random_mesh) - mean(grid)) < 1.0
    assert RANDOM_AREA_M > 240.0, "the matched area has to be larger than the grid's"


def test_an_impossible_area_fails_loudly() -> None:
    """A silent failure here would yield a disconnected mesh and plausible numbers."""
    with pytest.raises(RuntimeError, match="too large"):
        random_topology(16, area_m=5000.0, max_attempts=20)


def test_the_random_gateway_sits_at_a_corner_like_the_grids() -> None:
    """A gateway in the middle would shorten every path and make the mesh easier."""
    network = random_topology(16)
    gateway = network.node(network.gateway_id or "")
    others = [network.node(i) for i in network.node_ids() if i != gateway.id]
    assert all(
        gateway.x**2 + gateway.y**2 <= other.x**2 + other.y**2 for other in others
    )


# --- choosing the fault's node by role ---------------------------------------------


def test_the_role_resolves_to_a_gateway_neighbour_on_every_topology() -> None:
    for name, topology in TOPOLOGIES.items():
        network = topology()
        target = busiest_gateway_neighbour(network)
        assert target in network.neighbors(network.gateway_id or ""), name


def test_the_role_is_deterministic() -> None:
    """Ties are broken by id, so the same topology always yields the same target."""
    network = grid_topology(4, 4)
    assert busiest_gateway_neighbour(network) == busiest_gateway_neighbour(network)


def test_a_topology_without_a_gateway_is_refused() -> None:
    network = grid_topology(2, 2)
    network.gateway_id = None
    with pytest.raises(ValueError, match="no gateway"):
        busiest_gateway_neighbour(network)


# --- the fault survives the move ---------------------------------------------------


@pytest.mark.parametrize("topology_name", SECONDARY)
@pytest.mark.parametrize("scenario_id", FAULT_SCENARIO_IDS)
def test_every_re_aimed_fault_keeps_its_label_and_its_timing(
    scenario_id: str, topology_name: str
) -> None:
    original = get_scenario(scenario_id)
    moved = scenario_on(scenario_id, topology_name)
    assert moved.id == original.id
    assert moved.cause_label == original.cause_label, "a re-aimed fault is still itself"
    times = [event.time_s for event in moved.scheduled_events()]
    assert times and min(times) == FAULT_TIME_S
    assert len(times) == len(original.events)


@pytest.mark.parametrize("topology_name", SECONDARY)
def test_the_re_aimed_attacker_exists_and_is_a_real_relay(topology_name: str) -> None:
    """The commonest way this would break silently: aiming at a node id that is gone."""
    scenario = scenario_on("S4", topology_name)
    network = scenario.build()
    attacker = scenario.attacker_ids[0]
    assert attacker in network.node_ids()
    assert network.neighbors(attacker), "an attacker with no links drops nothing"
    for event in scenario.scheduled_events():
        event.action(network)
    assert network.node(attacker).drops_data
    assert network.node(attacker).is_up, "a blackhole keeps broadcasting OGMs"


@pytest.mark.parametrize("topology_name", SECONDARY)
def test_the_re_aimed_interference_zone_lands_on_the_mesh(topology_name: str) -> None:
    """A zone kept at the 4x4 grid's centre can miss a 5x5 mesh or a random one.

    Checked by effect rather than by coordinates: after the event, some link has to
    have more loss than a healthy one, or S2 has injected nothing while still being
    scored as interference.
    """
    scenario = scenario_on("S2", topology_name)
    network = scenario.build()
    healthy = {
        (u, v): network.link_loss(u, v) for u, v in network.graph.edges()
    }
    for event in scenario.scheduled_events():
        event.action(network)
    assert network.interference_zones
    assert any(
        network.link_loss(u, v) > healthy[(u, v)] for u, v in network.graph.edges()
    ), "the noisy patch touches no link on this topology"


@pytest.mark.parametrize("topology_name", SECONDARY)
def test_the_re_aimed_walk_moves_the_node_away_from_the_mesh(topology_name: str) -> None:
    """A fixed compass bearing walked the node *into* the mesh on the smaller grids."""
    scenario = scenario_on("S3", topology_name)
    network = scenario.build()
    before = {i: network.node(i).position for i in network.node_ids()}

    neighbour_counts = []
    for event in scenario.scheduled_events():
        event.action(network)
        moved = [i for i in network.node_ids() if network.node(i).position != before[i]]
        assert len(moved) == 1, "exactly one node moves"
        neighbour_counts.append(len(network.neighbors(moved[0])))

    assert neighbour_counts == sorted(neighbour_counts, reverse=True)
    assert neighbour_counts[-1] < len(network.neighbors(network.gateway_id or "")) + 1
    assert network.node(moved[0]).is_up


def test_the_negative_control_only_changes_its_topology() -> None:
    """Nothing to re-aim: N0 has no fault, and must not acquire one."""
    for name in SECONDARY:
        moved = scenario_on("N0", name)
        assert moved.events == ()
        assert not moved.has_fault()
        assert len(moved.build().node_ids()) == len(TOPOLOGIES[name]().node_ids())


def test_an_unknown_topology_is_refused() -> None:
    with pytest.raises(KeyError, match="unknown topology"):
        scenario_on("S4", "octagon")
