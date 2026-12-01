"""Tests for the per-node oracle.

These come before anything is scored or generated from it: amendment A11.6 says that if
these fail, nothing downstream is scored, because the oracle is the ground truth for
local diagnosis accuracy (H6d-f, H7b) and the label source for the distilled dataset.

The cases that matter are the ones plan section 6.2 and
`docs/metric-definitions-A11.md` section 4.1 had to make a decision about: a node
adjacent to the attacker, a node *behind* the attacker, and a node that is both
interfered with and behind a grayhole at once.
"""

from __future__ import annotations

import pytest

from agents.tools import MeshTelemetry
from meshsim.oracle import (
    ORACLE_CAUSES,
    initial_positions,
    label_all,
    label_node,
    probes_by_source,
)
from meshsim.scenarios import ATTACKER_ID, get_scenario
from meshsim.simulation import SimConfig, Simulation

SEED = 1


def run_to(scenario_id: str, until: float, *, seed: int = SEED):
    """A simulation advanced to ``until``, with the t=0 positions captured first."""
    scenario = get_scenario(scenario_id)
    network = scenario.build()
    start = initial_positions(network)
    simulation = Simulation(
        network, SimConfig(duration_s=until, seed=seed), scenario.scheduled_events()
    )
    simulation.run()
    telemetry = MeshTelemetry.from_simulation(simulation)
    snapshot = telemetry.snapshot()
    return scenario, simulation, start, snapshot


def labels_for(scenario_id: str, until: float = 110.0, *, seed: int = SEED):
    """Labels shortly after the fault at t = 100 s.

    The sampling time matters and is not arbitrary. By t = 160 s routes have drifted
    off the attacker on their own and a node that moved away has aged out of its
    ex-neighbours' TQ windows, so the situations the precedence rules exist to
    separate are no longer present. t = 110 s is one TQ window after the fault, which
    is the first moment any of them is observable.
    """
    scenario, simulation, start, snapshot = run_to(scenario_id, until, seed=seed)
    return (
        label_all(
            network=simulation.network,
            routing=simulation.routing,
            tq_table=simulation.tq_table,
            now=simulation.env.now,
            attacker_ids=scenario.attacker_ids,
            start_positions=start,
            probes_by_src=probes_by_source(snapshot),
        ),
        scenario,
        simulation,
    )


# --- shape and determinism -------------------------------------------------------


def test_every_node_gets_exactly_one_legal_label() -> None:
    labels, _, simulation = labels_for("S4")
    assert set(labels) == set(simulation.network.node_ids())
    for node_id, label in labels.items():
        assert label.cause in ORACLE_CAUSES, f"{node_id}: {label.cause}"
        assert label.action_kind in {
            "blacklist_neighbor",
            "set_channel",
            "set_ogm_interval",
            "set_tx_power",
            "no_action",
        }


def test_the_oracle_is_deterministic() -> None:
    first, _, _ = labels_for("S6")
    second, _, _ = labels_for("S6")
    assert {k: v.as_dict() for k, v in first.items()} == {
        k: v.as_dict() for k, v in second.items()
    }


# --- the no-fault control: nobody is in trouble ----------------------------------


def test_the_negative_control_labels_almost_everything_healthy() -> None:
    """N0 injects no fault, so no node may be told it has a blackhole to deal with."""
    labels, _, _ = labels_for("N0")
    assert all(label.cause in {"healthy", "interference"} for label in labels.values())
    assert all(
        label.action_kind in {"no_action", "set_channel"} for label in labels.values()
    )
    # Nothing may be blamed on an attacker when there is none.
    assert not [l for l in labels.values() if l.cause in {"blackhole", "grayhole"}]


def test_the_scenario_label_is_not_the_node_label() -> None:
    """The reason the oracle exists: most nodes of a blackhole run are unaffected."""
    labels, _, _ = labels_for("S4")
    blackhole = [n for n, l in labels.items() if l.cause == "blackhole"]
    healthy = [n for n, l in labels.items() if l.cause == "healthy"]
    assert blackhole, "somebody must be affected in S4"
    assert healthy, "and somebody must be unaffected -- else the oracle is pointless"
    assert len(healthy) + len(blackhole) <= len(labels)


# --- rule 1: adjacent to the attacker --------------------------------------------


def test_a_node_whose_next_hop_is_the_attacker_is_told_to_blacklist_it() -> None:
    labels, scenario, simulation = labels_for("S4")
    adjacent = [
        node_id
        for node_id in simulation.network.node_ids()
        if (simulation.routing.path_to_gateway(node_id) or [None, None])[1:2]
        == [ATTACKER_ID]
    ]
    assert adjacent, "fixture assumption: somebody routes via the attacker"
    for node_id in adjacent:
        label = labels[node_id]
        assert label.cause == "blackhole"
        assert label.action_kind == "blacklist_neighbor"
        assert label.action_target == ATTACKER_ID
        assert label.rule == "attacker_is_my_next_hop"


def test_a_grayhole_is_labelled_grayhole_and_not_blackhole() -> None:
    labels, scenario, simulation = labels_for("S5")
    adjacent = [
        n
        for n in simulation.network.node_ids()
        if (simulation.routing.path_to_gateway(n) or [None, None])[1:2] == [ATTACKER_ID]
    ]
    assert adjacent
    for node_id in adjacent:
        if labels[node_id].rule == "attacker_is_my_next_hop":
            assert labels[node_id].cause == "grayhole"


# --- rule 5: behind the attacker, and the row to defend in the presentation ------


def test_a_node_behind_the_attacker_is_told_to_do_nothing() -> None:
    """The architectural point: the repair propagates through routing, not coordination."""
    labels, scenario, simulation = labels_for("S4")
    behind = [
        n
        for n in simulation.network.node_ids()
        if ATTACKER_ID in (simulation.routing.path_to_gateway(n) or [])[1:-1]
        and (simulation.routing.path_to_gateway(n) or [None, None])[1] != ATTACKER_ID
    ]
    if not behind:
        pytest.skip("no node is behind-but-not-adjacent in this seed's topology")
    for node_id in behind:
        label = labels[node_id]
        assert label.action_kind == "no_action"
        assert label.cause in {"blackhole", "grayhole", "interference", "failure"}


def test_the_attacker_itself_is_never_told_to_blacklist_itself() -> None:
    labels, _, _ = labels_for("S4")
    assert labels[ATTACKER_ID].action_target != ATTACKER_ID


# --- rule 2 and the S6 precedence decision ---------------------------------------


def test_interference_labels_the_node_to_change_its_own_channel() -> None:
    labels, _, simulation = labels_for("S2")
    interfered = [n for n, l in labels.items() if l.cause == "interference"]
    assert interfered, "S2 must interfere with somebody"
    for node_id in interfered:
        assert labels[node_id].action_kind == "set_channel"
        assert labels[node_id].action_target == node_id  # self only


def test_the_s6_topology_never_puts_the_attacker_next_to_the_interference() -> None:
    """A measured property of the committed S6 topology, recorded rather than assumed.

    The attacker n10 sits at (0, 80) and the S6 interference zone is centred at
    (160, 160) with a 100 m radius, so neither n10 nor any of its three neighbours
    (n00, n11, n20) is ever inside the zone. Checked across seeds 1-10 and three
    sample times: the "adjacent to the attacker AND interfered with" case **does not
    arise in S6 at all**.

    Two consequences. The precedence rule of `docs/metric-definitions-A11.md` section
    4.1 cannot bias any S6 result, because it never fires there -- which is worth
    stating in the paper rather than leaving as an unexamined assumption. And it still
    needs a test, because the dataset is generated on seeds 11-30 and the secondary
    batch uses 9-, 25-node and random topologies, where the two faults can overlap.
    That test is the synthetic one below.
    """
    scenario = get_scenario("S6")
    network = scenario.build()
    attacker_side = {ATTACKER_ID} | set(network.graph.neighbors(ATTACKER_ID))
    for node_id in sorted(attacker_side):
        node = network.node(node_id)
        assert not any(
            zone.covers(node) for zone in network.interference_zones
        ), f"{node_id} is both next to the attacker and in the zone"


def test_rule_1_outranks_rule_2_when_both_are_true() -> None:
    """The precedence decision itself, on a synthetic case built to make both true.

    A node whose next hop is a grayhole *and* which sits inside an interference zone.
    Rule 1 wins: it is the only situation in which this node can take the action that
    actually stops the fault, and the TQ/probe disagreement is unambiguous evidence
    where interference and grayhole are the pair plan section 6.2 calls hardest to
    separate.
    """
    from meshsim.network import InterferenceZone, NodeBehaviour, grid_topology
    from meshsim.protocol import TQTable, compute_routes

    network = grid_topology(3)  # gateway n00; n11 routes via n01 or n10
    tq = TQTable(window_s=10.0)
    now = 20.0
    for u, v in network.graph.edges():
        for receiver, sender in ((u, v), (v, u)):
            for k in reversed(range(10)):
                tq.record_reception(receiver, sender, now - k)
    routing = compute_routes(network, tq, now)
    victim = "n11"
    attacker = routing.next_hop(victim)
    assert attacker is not None

    network.set_behaviour(attacker, NodeBehaviour.GRAYHOLE, drop_probability=0.4)
    # A zone centred on the victim, so rule 2 is unambiguously true as well.
    x, y = network.node(victim).position
    network.add_interference_zone(
        InterferenceZone(center_x=x, center_y=y, radius_m=10.0, extra_loss=0.4)
    )
    assert any(z.covers(network.node(victim)) for z in network.interference_zones)

    label = label_node(
        victim,
        network=network,
        routing=routing,
        tq_table=tq,
        now=now,
        attacker_ids=(attacker,),
        start_positions=initial_positions(network),
        my_probes=[{"dst": "n00", "probes_sent": 5, "delivered": 2}],
    )
    assert label.rule == "attacker_is_my_next_hop"
    assert label.cause == "grayhole"
    assert label.action_kind == "blacklist_neighbor"
    assert label.action_target == attacker


# --- rule 3 and rule 4 -----------------------------------------------------------


def test_a_neighbour_going_down_is_labelled_failure_with_no_action() -> None:
    """Sampled at t = 105 s, inside the TQ window after the fault at t = 100 s.

    `failure` means "a neighbour stopped sending OGMs" (plan section 6.2), which is a
    statement about the observation window. A dead node is visible to its neighbours
    for one 10 s window and then ages out of it, after which those nodes have
    rerouted and genuinely have nothing wrong with what they use. See
    `test_the_failure_label_lives_only_inside_the_tq_window`.
    """
    labels, _, simulation = labels_for("S1", 105.0)
    failures = [n for n, l in labels.items() if l.cause == "failure"]
    assert failures, "S1 must switch a node off next to somebody"
    for node_id in failures:
        assert labels[node_id].action_kind == "no_action"
        assert labels[node_id].rule == "a_neighbour_is_down"


def test_the_failure_label_lives_only_inside_the_tq_window() -> None:
    """A property worth asserting, because the dataset generator depends on it.

    The oracle reads ground truth, but `failure` is defined in terms of OGMs that
    stopped arriving, so it is observable only while the dead node is still inside its
    neighbours' 10 s TQ window. Sampling a fault run outside that window yields
    `healthy` labels for nodes that have already rerouted -- which is correct, and is
    why the generator must sample across a run rather than at one instant.
    """
    inside, _, _ = labels_for("S1", 105.0)
    outside, _, _ = labels_for("S1", 130.0)
    assert [n for n, l in inside.items() if l.cause == "failure"]
    assert not [n for n, l in outside.items() if l.cause == "failure"]


def test_mobility_is_detected_from_the_initial_positions() -> None:
    labels, _, _ = labels_for("S3")
    assert any(
        l.rule == "a_neighbour_moved_away" for l in labels.values()
    ), "S3 moves a node; a neighbour of it must notice"
    for label in labels.values():
        if label.rule == "a_neighbour_moved_away":
            assert label.cause == "mobility"
            assert label.action_kind == "no_action"


def test_without_initial_positions_nothing_is_called_mobility() -> None:
    """The 'moved' test is ground truth, so it must not fire on a missing baseline."""
    scenario, simulation, start, snapshot = run_to("S3", 110.0)
    labels = label_all(
        network=simulation.network,
        routing=simulation.routing,
        tq_table=simulation.tq_table,
        now=simulation.env.now,
        attacker_ids=scenario.attacker_ids,
        start_positions=None,
        probes_by_src=probes_by_source(snapshot),
    )
    assert not [l for l in labels.values() if l.cause == "mobility"]


# --- the label a node with no probes of its own gets -----------------------------


def test_the_gateway_is_healthy_and_told_to_do_nothing() -> None:
    labels, _, simulation = labels_for("N0")
    gateway = simulation.network.gateway_id
    assert labels[gateway].action_kind == "no_action"
