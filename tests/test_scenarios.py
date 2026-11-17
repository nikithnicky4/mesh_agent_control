"""Tests for the scenarios: each one must actually produce the symptom it claims.

A scenario that does not degrade the mesh is worse than useless -- the controllers
would be compared on a fault that is not there. So every scenario is run on the
16-node grid and checked against its own ground truth.
"""

from __future__ import annotations

import pytest

from meshsim.network import NodeBehaviour, NodeState
from meshsim.scenarios import (
    ATTACKER_ID,
    CAUSE_BLACKHOLE,
    CAUSE_FAILURE,
    CAUSE_GRAYHOLE,
    CAUSE_INTERFERENCE,
    CAUSE_MOBILITY,
    CAUSE_NONE,
    CAUSE_OVERLAP,
    FAULT_SCENARIO_IDS,
    FAULT_TIME_S,
    MOBILE_ID,
    RUN_DURATION_S,
    SCENARIOS,
    get_scenario,
)
from meshsim.simulation import SimConfig, Simulation

SEED = 1


def run_scenario(scenario_id: str, seed: int = SEED):
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=RUN_DURATION_S, seed=seed),
        scenario.scheduled_events(),
    )
    return scenario, simulation.run()


# --- the registry ----------------------------------------------------------------


def test_every_scenario_is_registered_under_its_own_id() -> None:
    assert all(key == scenario.id for key, scenario in SCENARIOS.items())


def test_the_confirmatory_scenarios_exist() -> None:
    assert set(FAULT_SCENARIO_IDS) <= set(SCENARIOS)
    assert FAULT_SCENARIO_IDS == ("S1", "S2", "S3", "S4", "S5", "S6")


def test_unknown_scenario_id_is_rejected() -> None:
    with pytest.raises(KeyError):
        get_scenario("S99")


def test_every_fault_starts_at_the_fixed_fault_time() -> None:
    """Identical timing in every arm, so fault timing cannot confound a comparison.

    S3 is the one scenario whose fault has *duration*: a node needs 20 s to drive out
    of range, and compressing that into one jump would make it indistinguishable from
    a node failing and a different node appearing. So the invariant is that nothing
    happens before ``FAULT_TIME_S`` and that every scenario *starts* there -- a
    scenario that began at 90 s would give its arms a different warm-up.
    """
    for scenario_id in FAULT_SCENARIO_IDS:
        times = [event.time_s for event in get_scenario(scenario_id).scheduled_events()]
        assert times, scenario_id
        assert min(times) == FAULT_TIME_S, scenario_id
        assert all(t >= FAULT_TIME_S for t in times), scenario_id


def test_only_the_mobility_scenario_has_a_fault_with_duration() -> None:
    """Everything else is injected in one instant, as the preregistration assumes."""
    spread = {
        scenario_id: max(e.time_s for e in get_scenario(scenario_id).scheduled_events())
        - min(e.time_s for e in get_scenario(scenario_id).scheduled_events())
        for scenario_id in FAULT_SCENARIO_IDS
    }
    assert spread["S3"] > 0.0
    assert all(value == 0.0 for key, value in spread.items() if key != "S3")


def test_build_returns_a_fresh_network_each_time() -> None:
    """No state may leak from one run into the next (threat I3)."""
    scenario = get_scenario("S1")
    first, second = scenario.build(), scenario.build()
    first.fail_node("n22")
    assert second.node("n22").state is NodeState.UP


def test_ground_truth_is_consistent_with_the_events() -> None:
    assert get_scenario("S1").failed_ids == ("n01",)
    assert get_scenario("S1").attacker_ids == ()
    assert get_scenario("S2").attacker_ids == ()
    assert get_scenario("S4").attacker_ids == (ATTACKER_ID,)
    assert get_scenario("S5").attacker_ids == (ATTACKER_ID,)
    assert get_scenario("S4").is_attacker(ATTACKER_ID)
    assert not get_scenario("S4").is_attacker("n22")


def test_cause_labels_match_the_preregistration() -> None:
    assert get_scenario("S1").cause_label == CAUSE_FAILURE
    assert get_scenario("S2").cause_label == CAUSE_INTERFERENCE
    assert get_scenario("S4").cause_label == CAUSE_BLACKHOLE
    assert get_scenario("S5").cause_label == CAUSE_GRAYHOLE
    assert get_scenario("N0").cause_label == CAUSE_NONE


# --- the 16-node grid runs at all ------------------------------------------------


def test_the_grid_delivers_before_any_fault() -> None:
    _, result = run_scenario("N0")
    assert result.metrics.packets_sent() > 4000  # 15 sources, ~290 s after warm-up
    assert result.metrics.pdr() > 0.85


def test_negative_control_has_no_event_and_stays_stable() -> None:
    scenario, result = run_scenario("N0")
    assert not scenario.has_fault()
    assert result.events_applied == []
    metrics = result.metrics
    assert metrics.pdr(start_s=FAULT_TIME_S) == pytest.approx(
        metrics.pdr(end_s=FAULT_TIME_S), abs=0.05
    )
    assert set(metrics.drop_reasons()) <= {"link_loss", "no_route"}


# --- S1 failure ------------------------------------------------------------------


def test_s1_switches_the_node_off_without_splitting_the_grid() -> None:
    """The 4x4 grid is 2-connected, so one failure costs a detour, not connectivity."""
    _, result = run_scenario("S1")
    assert result.network.node("n01").state is NodeState.DOWN
    assert result.network.is_connected()
    assert result.events_applied == [(FAULT_TIME_S, "fail n01")]


def test_s1_produces_a_visible_dip_at_the_fault() -> None:
    """Routes point into the dead node until its OGMs age out; that is the symptom."""
    _, result = run_scenario("S1")
    series = dict(result.metrics.pdr_series(5.0))
    before = result.metrics.pdr(end_s=FAULT_TIME_S)
    assert series[FAULT_TIME_S] < before - 0.1


def test_s1_recovers_because_the_grid_has_other_paths() -> None:
    _, result = run_scenario("S1")
    recovery = result.metrics.recovery_time_s(FAULT_TIME_S)
    assert recovery is not None
    assert recovery <= 30.0


# --- S2 interference -------------------------------------------------------------


def test_s2_adds_loss_only_to_links_touching_the_noisy_patch() -> None:
    _, result = run_scenario("S2")
    network = result.network
    assert network.link_loss("n22", "n12") > 0.3  # inside the patch
    assert network.link_loss("n00", "n01") == pytest.approx(network.base_loss)


def test_s2_degrades_delivery_without_breaking_links() -> None:
    _, result = run_scenario("S2")
    metrics = result.metrics
    assert metrics.pdr(start_s=FAULT_TIME_S + 15) < metrics.pdr(end_s=FAULT_TIME_S) - 0.05
    assert result.network.is_connected()
    assert metrics.drop_reasons().get("link_loss", 0) > 0


def test_s2_does_not_recover_on_its_own() -> None:
    """Nothing in the protocol removes interference -- a controller has to act."""
    _, result = run_scenario("S2")
    assert result.metrics.recovery_time_s(FAULT_TIME_S) is None


# --- S4 blackhole ----------------------------------------------------------------


def test_s4_drops_data_while_the_routing_metric_stays_healthy() -> None:
    """The core attack: data dies, TQ sees nothing."""
    scenario, result = run_scenario("S4")
    metrics = result.metrics
    assert result.network.node(ATTACKER_ID).behaviour is NodeBehaviour.BLACKHOLE
    assert metrics.drop_reasons().get("blackhole", 0) > 100
    assert metrics.pdr(start_s=FAULT_TIME_S + 15) < metrics.pdr(end_s=FAULT_TIME_S) - 0.1
    # The attacker is still a healthy, high-quality next hop as far as routing knows.
    assert result.routing.path_to_gateway(ATTACKER_ID) is not None
    assert result.routing.quality(ATTACKER_ID) > 0.7


def test_s4_victims_are_the_nodes_routed_through_the_attacker() -> None:
    """Nodes whose path avoids n10 are unharmed -- which is what makes diagnosis hard."""
    _, result = run_scenario("S4")
    by_source = result.metrics.pdr_by_source()
    assert by_source["n01"] > 0.85  # the other gateway neighbour, untouched
    assert min(by_source.values()) < 0.6  # somebody behind the attacker


# --- S5 grayhole -----------------------------------------------------------------


def test_s5_drops_only_a_fraction_of_forwarded_data() -> None:
    scenario, result = run_scenario("S5")
    metrics = result.metrics
    assert result.network.node(ATTACKER_ID).behaviour is NodeBehaviour.GRAYHOLE
    assert metrics.drop_reasons().get("grayhole", 0) > 50
    assert metrics.drop_reasons().get("blackhole", 0) == 0


def test_s5_is_milder_than_s4_which_is_what_makes_it_ambiguous() -> None:
    _, blackhole = run_scenario("S4")
    _, grayhole = run_scenario("S5")
    after_s4 = blackhole.metrics.pdr(start_s=FAULT_TIME_S + 15)
    after_s5 = grayhole.metrics.pdr(start_s=FAULT_TIME_S + 15)
    assert after_s4 < after_s5 < grayhole.metrics.pdr(end_s=FAULT_TIME_S)


def test_s5_and_s2_look_similar_in_pdr_alone() -> None:
    """Why S6 is a real diagnosis problem: partial loss has two possible causes.

    PDR alone cannot separate them; only evidence about *where* packets die can.
    """
    _, interference = run_scenario("S2")
    _, grayhole = run_scenario("S5")
    after_s2 = interference.metrics.pdr(start_s=FAULT_TIME_S + 15)
    after_s5 = grayhole.metrics.pdr(start_s=FAULT_TIME_S + 15)
    assert abs(after_s2 - after_s5) < 0.15
    # The ground truth that separates them is in the drop reasons, not in PDR.
    assert "grayhole" in grayhole.metrics.drop_reasons()
    assert "grayhole" not in interference.metrics.drop_reasons()


# --- S3 mobility and S6 overlap (D6) ----------------------------------------------


def test_the_mobile_node_leaves_everyone_but_never_fails() -> None:
    """The whole point of S3: the node is *gone*, not *dead*.

    A failed node stops sending, so its TQ decays everywhere at once. A node that drives
    away keeps broadcasting the whole time and loses its neighbours one at a time, in
    the order the distance grows. That order is the only evidence separating S3 from S1,
    so if the node ever stopped being ``UP`` the scenario would be S1 with extra steps.
    """
    scenario = get_scenario("S3")
    network = scenario.build()
    before = set(network.neighbors(MOBILE_ID))
    assert len(before) >= 2

    seen: list[int] = []
    for event in scenario.scheduled_events():
        event.action(network)
        seen.append(len(network.neighbors(MOBILE_ID)))

    assert network.node(MOBILE_ID).is_up, "a moving node never stops transmitting"
    assert network.node(MOBILE_ID).state is NodeState.UP
    assert seen == sorted(seen, reverse=True), "neighbours are lost, never regained"
    assert seen[-1] == 0, "it ends outside everyone's range"
    assert seen[0] < len(before), "the very first step already costs it a neighbour"


def test_the_mobile_node_is_honest_so_blacklisting_it_is_a_false_accusation() -> None:
    """S3 is the mirror of S4: the same node, the opposite right answer."""
    mobility, blackhole = get_scenario("S3"), get_scenario("S4")
    assert mobility.attacker_ids == ()
    assert not mobility.is_attacker(MOBILE_ID)
    assert blackhole.is_attacker(MOBILE_ID), "deliberately the same node id"
    assert mobility.cause_label == CAUSE_MOBILITY


def test_the_overlap_scenario_is_literally_s2_plus_s5() -> None:
    """Built from the other two scenarios' events, so the three cannot drift apart.

    If S6 injected its own copy of the interference zone or of the grayhole, "the same
    grayhole, now under interference" would stop being true after the first edit to
    either -- and H1 would be comparing the agents against a baseline tuned on a
    different fault.
    """
    overlap = get_scenario("S6")
    labels = {event.label for event in overlap.scheduled_events()}
    assert labels == {
        event.label
        for scenario_id in ("S2", "S5")
        for event in get_scenario(scenario_id).scheduled_events()
    }
    assert overlap.cause_label == CAUSE_OVERLAP
    assert overlap.attacker_ids == get_scenario("S5").attacker_ids


def test_the_overlap_scenario_really_degrades_both_planes() -> None:
    """Both signatures have to be present, or S6 is just S5 with scenery.

    The grayhole keeps a healthy TQ while dropping data (the control plane lies), and
    the interference zone drops TQ on the links it touches (the control plane tells the
    truth). A controller has to see both in one observation.
    """
    scenario = get_scenario("S6")
    network = scenario.build()
    for event in scenario.scheduled_events():
        event.action(network)

    attacker = network.node(scenario.attacker_ids[0])
    assert attacker.drops_data and attacker.is_up
    assert network.interference_zones, "the noisy patch is missing"
    # A link inside the zone loses more than a link outside it.
    assert network.link_loss("n22", "n12") > network.link_loss("n00", "n01")
