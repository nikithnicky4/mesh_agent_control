"""Tests for the digital twin.

Two things have to be true of it, and they pull in opposite directions:

* it must see **more** than a static check of the configuration -- otherwise there is
  no reason to run a simulation inside the validator at all, and the most interesting
  unsafe plan in the study (moving one node to another channel) would be approved;
* it must see **less** than the real run -- it must not be able to tell a blackhole
  from an honest relay, or the safety layer would be diagnosing the attack and the
  agents would be measuring the validator.

Both are tested here, because both are easy to break by accident later.
"""

from __future__ import annotations

from meshsim.network import grid_topology, line_topology
from meshsim.protocol import compute_routes
from meshsim.scenarios import ATTACKER_ID, get_scenario
from meshsim.simulation import SimConfig, Simulation
from meshsim.twin import overhead_factor, replay

SEED = 1


def advanced_grid(duration_s: float = 60.0, scenario_id: str = "N0"):
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=duration_s, seed=SEED),
        scenario.scheduled_events(),
    )
    simulation.run()
    return simulation


# --- the overhead measure --------------------------------------------------------


def test_overhead_factor_is_one_at_the_defaults() -> None:
    assert overhead_factor(grid_topology(4, 4)) == 1.0


def test_halving_the_interval_everywhere_doubles_the_control_traffic() -> None:
    """The number the budget is expressed in, checked by hand once."""
    network = grid_topology(4, 4)
    for node_id in network.node_ids():
        network.set_ogm_interval(node_id, 0.5)
    assert overhead_factor(network) == 2.0


def test_a_dead_node_stops_costing_overhead() -> None:
    network = grid_topology(4, 4)
    network.fail_node("n33")
    assert overhead_factor(network) == 1.0  # measured over live nodes only


# --- what the twin sees that a static check cannot -------------------------------


def test_a_healthy_mesh_replays_as_healthy() -> None:
    simulation = advanced_grid()
    outcome = replay(
        simulation.network, simulation.tq_table, now=simulation.env.now, seed=SEED
    )
    assert outcome.connected
    assert outcome.isolated_nodes == []
    assert outcome.nodes_without_route == []
    assert outcome.overhead_factor == 1.0
    assert outcome.samples > 1, "the horizon must actually be sampled over time"


def test_the_twin_catches_a_channel_change_the_routing_table_cannot_yet_see() -> None:
    """The reason the validator runs a simulation instead of reading the config.

    Moving n33 to another channel breaks its links at once, but the TQ table still
    holds the OGMs it received seconds ago, so a route to it still exists *now*. Only
    running forward -- with those receptions ageing out and no new ones arriving --
    shows that the node ends up with no route at all.
    """
    simulation = advanced_grid()
    now = simulation.env.now
    simulation.network.set_channel("n33", 11)

    # Static view: routing still believes in the node it has just lost.
    routing = compute_routes(simulation.network, simulation.tq_table, now)
    assert "n33" in routing.reachable_nodes()

    # Forward view: it is stranded.
    outcome = replay(simulation.network, simulation.tq_table, now=now, seed=SEED)
    assert "n33" in outcome.nodes_without_route
    assert "n33" in outcome.isolated_nodes
    assert not outcome.connected


def test_the_twin_catches_an_interval_that_thins_out_the_tq_table() -> None:
    """A 5 s interval inside a 10 s window leaves two OGMs per link, and TQ decays.

    Nothing about this is visible in the configuration: the link graph is untouched
    and every route still exists at the instant the change is applied.
    """
    simulation = advanced_grid()
    now = simulation.env.now
    for node_id in simulation.network.node_ids():
        simulation.network.set_ogm_interval(node_id, 5.0)
    outcome = replay(
        simulation.network, simulation.tq_table, now=now, seed=SEED, horizon_s=20.0
    )
    assert outcome.overhead_factor < 1.0  # fewer broadcasts than the default
    assert outcome.connected, "the radio links are untouched by an interval change"


def test_blacklisting_a_cut_vertex_strands_everything_behind_it() -> None:
    """On the line G-A-B-C, no path may pass through A, so B and C lose their route.

    A keeps its own route (batman-adv blacklist semantics, B6) -- what disappears is
    everything that needed A as a relay. This is the cost of a false accusation.
    """
    simulation = Simulation(line_topology(), SimConfig(duration_s=60.0, seed=SEED))
    simulation.run()
    outcome = replay(
        simulation.network,
        simulation.tq_table,
        now=simulation.env.now,
        seed=SEED,
        blacklist={"A"},
    )
    assert set(outcome.nodes_without_route) == {"B", "C"}


# --- what the twin must not see --------------------------------------------------


def test_the_twin_cannot_see_the_attack() -> None:
    """Replaying an S4 mesh reports a perfectly healthy network.

    The copy *contains* the attacker's drop probability -- it is a deep copy of the
    simulator state, as the project plan specifies. The twin simply never generates a
    data packet (``sources=()``), so it has nothing to observe it with. That is what
    keeps the safety layer from becoming an oracle that answers RQ1 and RQ3 for free.
    """
    simulation = advanced_grid(duration_s=150.0, scenario_id="S4")
    assert simulation.network.node(ATTACKER_ID).drops_data, "the attack is active"
    outcome = replay(
        simulation.network, simulation.tq_table, now=simulation.env.now, seed=SEED
    )
    assert outcome.connected
    assert outcome.nodes_without_route == []
    assert outcome.isolated_nodes == []


def test_a_replay_never_touches_the_live_run() -> None:
    """The validator may be called at any time; it must be free of side effects."""
    simulation = advanced_grid(duration_s=150.0, scenario_id="S4")
    before_time = simulation.env.now
    before_packets = simulation.metrics.packets_sent()
    before_pdr = simulation.metrics.pdr()
    before_links = simulation.network.graph.number_of_edges()
    before_tq = simulation.tq_table.tq("n00", "n10", before_time, 1.0)

    replay(
        simulation.network,
        simulation.tq_table,
        now=before_time,
        seed=SEED,
        blacklist={"n10"},
        horizon_s=30.0,
    )

    assert simulation.env.now == before_time
    assert simulation.metrics.packets_sent() == before_packets
    assert simulation.metrics.pdr() == before_pdr
    assert simulation.network.graph.number_of_edges() == before_links
    assert simulation.tq_table.tq("n00", "n10", before_time, 1.0) == before_tq
    assert simulation.blacklist == set()


def test_two_replays_of_the_same_state_agree() -> None:
    """Deterministic, so a verdict can be reproduced from the run seed."""
    simulation = advanced_grid()
    first = replay(
        simulation.network, simulation.tq_table, now=simulation.env.now, seed=SEED
    )
    second = replay(
        simulation.network, simulation.tq_table, now=simulation.env.now, seed=SEED
    )
    assert first == second
