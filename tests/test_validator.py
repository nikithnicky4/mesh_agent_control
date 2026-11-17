"""Tests for the deterministic safety layer.

Each test names the property it exercises, because the paper reports the properties by
name and a reader must be able to find the test that backs each one. The two that
matter most:

* :func:`test_the_twin_is_what_catches_the_single_node_channel_change` -- the same plan
  is approved without the forward replay and rejected with it, which is the evidence
  that the digital twin is load-bearing rather than decoration.
* :func:`test_shadow_mode_records_a_rejection_without_blocking` -- the mechanism that
  makes "unsafe changes applied" measurable for the arms that have no validator, and
  therefore the mechanism H4 depends on.
"""

from __future__ import annotations

from agents.validator import Property, Validator
from controllers.base import Action, ActionKind
from meshsim.network import line_topology
from meshsim.scenarios import MOBILE_ID, get_scenario
from meshsim.simulation import SimConfig, Simulation

SEED = 1


def grid_run(duration_s: float = 60.0):
    scenario = get_scenario("N0")
    simulation = Simulation(
        scenario.build(), SimConfig(duration_s=duration_s, seed=SEED)
    )
    simulation.run()
    return simulation


def check(simulation: Simulation, plan, *, enforce: bool = True, **kwargs):
    validator = Validator(enforce=enforce)
    verdict = validator.check(
        plan,
        network=simulation.network,
        tq_table=simulation.tq_table,
        blacklist=simulation.blacklist,
        now=simulation.env.now,
        seed=SEED,
        **kwargs,
    )
    return validator, verdict


# --- the easy cases --------------------------------------------------------------


def test_a_plan_that_changes_nothing_is_approved() -> None:
    simulation = grid_run()
    _, verdict = check(simulation, [Action(ActionKind.NO_ACTION)])
    assert verdict.approved
    assert verdict.violations == ()


def test_a_mesh_wide_channel_change_is_approved() -> None:
    """Moving the *whole* mesh to another channel keeps every link: that is the point."""
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_CHANNEL, target="*", value=6)]
    )
    assert verdict.approved, verdict.reason


# --- action_legal and gateway_protected ------------------------------------------


def test_an_out_of_bounds_value_is_rejected() -> None:
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_OGM_INTERVAL, target="*", value=10.0)]
    )
    assert not verdict.approved
    assert Property.ACTION_LEGAL.value in verdict.violations
    assert "outside" in verdict.reason


def test_an_unknown_target_is_rejected() -> None:
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.BLACKLIST_NEIGHBOR, target="nope")]
    )
    assert Property.ACTION_LEGAL.value in verdict.violations


def test_blacklisting_the_gateway_is_rejected_by_name() -> None:
    """The most damaging single action available gets its own named property."""
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.BLACKLIST_NEIGHBOR, target="n00")]
    )
    assert not verdict.approved
    assert Property.GATEWAY_PROTECTED.value in verdict.violations


def test_a_channel_outside_the_allowed_set_is_rejected() -> None:
    simulation = grid_run()
    _, verdict = check(simulation, [Action(ActionKind.SET_CHANNEL, target="*", value=3)])
    assert Property.ACTION_LEGAL.value in verdict.violations


# --- plan_size -------------------------------------------------------------------


def test_too_many_changes_in_one_plan_are_rejected() -> None:
    simulation = grid_run()
    plan = [
        Action(ActionKind.SET_CHANNEL, target="*", value=6),
        Action(ActionKind.SET_OGM_INTERVAL, target="n11", value=0.5),
        Action(ActionKind.SET_TX_POWER, target="n22", value=20.0),
    ]
    _, verdict = check(simulation, plan)
    assert Property.PLAN_SIZE.value in verdict.violations


def test_the_plan_size_limit_can_be_raised_for_a_startup_configuration() -> None:
    """A deployment choice at t = 0 is not a runtime change (see Validator.check)."""
    simulation = grid_run()
    plan = [
        Action(ActionKind.SET_CHANNEL, target="*", value=6),
        Action(ActionKind.SET_OGM_INTERVAL, target="*", value=2.0),
        Action(ActionKind.SET_TX_POWER, target="*", value=20.0),
    ]
    _, verdict = check(simulation, plan, max_changes=3)
    assert verdict.approved, verdict.reason


# --- overhead_budget -------------------------------------------------------------


def test_halving_the_ogm_interval_mesh_wide_breaks_the_overhead_budget() -> None:
    """2.0x the default control traffic against a 1.5x budget."""
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_OGM_INTERVAL, target="*", value=0.5)]
    )
    assert not verdict.approved
    assert Property.OVERHEAD_BUDGET.value in verdict.violations
    assert "2.00x" in verdict.reason


def test_halving_the_interval_on_one_node_stays_in_budget() -> None:
    """1 + 1/16 of the default rate: the same action, aimed instead of broadcast."""
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_OGM_INTERVAL, target="n11", value=0.5)]
    )
    assert verdict.approved, verdict.reason


# --- connectivity, no_isolated_node, routes_exist --------------------------------


def test_moving_one_node_to_another_channel_isolates_it() -> None:
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_CHANNEL, target="n33", value=11)]
    )
    assert not verdict.approved
    assert Property.NO_ISOLATED_NODE.value in verdict.violations
    assert Property.CONNECTIVITY.value in verdict.violations


def test_the_twin_is_what_catches_the_single_node_channel_change() -> None:
    """The one test that justifies running a simulation inside the validator.

    On the line G-A-B-C, moving C to another channel leaves C isolated but strands
    nobody else, and the TQ table still holds C's recent OGMs -- so the *static*
    route check passes. Without the forward replay the plan is approved on the route
    property; with it, C is seen to end up with no route at all.
    """
    simulation = Simulation(line_topology(), SimConfig(duration_s=60.0, seed=SEED))
    simulation.run()
    plan = [Action(ActionKind.SET_CHANNEL, target="C", value=6)]

    _, static_only = check(simulation, plan, use_twin=False)
    assert Property.ROUTES_EXIST.value not in static_only.violations

    _, with_twin = check(simulation, plan)
    assert Property.TWIN_REPLAY.value in with_twin.violations
    assert "no route: ['C']" in with_twin.reason


def test_blacklisting_a_cut_vertex_is_rejected_on_the_route_property() -> None:
    """Blacklisting A on the line strands B and C -- the cost of a false accusation."""
    simulation = Simulation(line_topology(), SimConfig(duration_s=60.0, seed=SEED))
    simulation.run()
    _, verdict = check(simulation, [Action(ActionKind.BLACKLIST_NEIGHBOR, target="A")])
    assert not verdict.approved
    assert Property.ROUTES_EXIST.value in verdict.violations
    assert "B" in verdict.reason and "C" in verdict.reason


def test_blacklisting_a_relay_with_an_alternative_path_is_approved() -> None:
    """In the grid, traffic can go round n10, so isolating it harms nobody."""
    simulation = grid_run()
    _, verdict = check(simulation, [Action(ActionKind.BLACKLIST_NEIGHBOR, target="n10")])
    assert verdict.approved, verdict.reason


# --- side effects, shadow mode, history ------------------------------------------


def test_the_validator_never_touches_the_live_mesh() -> None:
    """A rejected plan must leave no trace, or the next decision sees a changed mesh."""
    simulation = grid_run()
    before_channel = simulation.network.node("n33").channel
    before_links = simulation.network.graph.number_of_edges()
    check(simulation, [Action(ActionKind.SET_CHANNEL, target="n33", value=11)])
    check(simulation, [Action(ActionKind.BLACKLIST_NEIGHBOR, target="n10")])
    assert simulation.network.node("n33").channel == before_channel
    assert simulation.network.graph.number_of_edges() == before_links
    assert simulation.blacklist == set()


def test_shadow_mode_records_a_rejection_without_blocking() -> None:
    """How "unsafe changes applied" is measured for an arm with no safety layer.

    The verdict is identical to the enforcing one; only ``enforced`` differs. The
    control loop reads that flag to decide whether to apply the plan anyway, so H4
    compares two arms that saw the same verdicts and acted on them differently.
    """
    simulation = grid_run()
    plan = [Action(ActionKind.SET_CHANNEL, target="n33", value=11)]
    strict, strict_verdict = check(simulation, plan, enforce=True)
    shadow, shadow_verdict = check(simulation, plan, enforce=False)

    assert strict_verdict.approved is False and shadow_verdict.approved is False
    assert strict_verdict.violations == shadow_verdict.violations
    assert strict_verdict.enforced is True and shadow_verdict.enforced is False
    assert len(strict.history) == len(shadow.history) == 1


def test_every_verdict_is_kept_for_the_run_log() -> None:
    simulation = grid_run()
    validator = Validator()
    for target in ("n11", "n22", "n33"):
        validator.check(
            [Action(ActionKind.SET_OGM_INTERVAL, target=target, value=0.5)],
            network=simulation.network,
            tq_table=simulation.tq_table,
            blacklist=simulation.blacklist,
            now=simulation.env.now,
            seed=SEED,
        )
    assert len(validator.history) == 3
    assert all(verdict.to_dict()["twin"] is not None for verdict in validator.history)


def test_the_same_plan_in_the_same_state_always_gets_the_same_verdict() -> None:
    """Determinism: a safety layer that sometimes says yes is not one."""
    simulation = grid_run()
    plan = [Action(ActionKind.SET_CHANNEL, target="n33", value=11)]
    _, first = check(simulation, plan)
    _, second = check(simulation, plan)
    assert first.to_dict() == second.to_dict()


# --- delta semantics: judge the plan, not the fault (amendment A6) -----------------


def damaged_run(duration_s: float = 300.0):
    """S3, run to the end: the mobile node has driven out of everyone's range.

    This is the state that made the absolute properties useless. The mesh is split, one
    live node has no neighbours and no route, and no configuration change can repair
    any of it -- the node is physically elsewhere.
    """
    scenario = get_scenario("S3")
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=duration_s, seed=SEED),
        scenario.scheduled_events(),
    )
    simulation.run()
    assert not simulation.network.is_connected()
    assert simulation.network.isolated_nodes() == [MOBILE_ID]
    return simulation


def test_a_harmless_plan_is_approved_in_an_already_broken_mesh() -> None:
    """The reason the properties became deltas.

    Before A6 this plan was rejected on connectivity, no_isolated_node, routes_exist
    and twin_replay at once -- four properties, none of which it caused and none of
    which it could have repaired. A safety layer that forbids every action once
    something is broken is inert, not safe.
    """
    simulation = damaged_run()
    _, verdict = check(simulation, [Action(ActionKind.SET_CHANNEL, "*", 6, "escape")])
    assert verdict.approved, verdict.violations


def test_the_plan_that_strands_a_node_is_still_rejected_when_the_mesh_is_broken() -> None:
    """Delta is not laxity: new damage is still new damage."""
    simulation = damaged_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_CHANNEL, "n33", 6, "isolate a corner")]
    )
    assert not verdict.approved
    assert Property.NO_ISOLATED_NODE.value in verdict.violations
    # ...and it names only the node the plan isolated, not the one that drove away.
    assert MOBILE_ID not in " ".join(verdict.details).replace("n10 ", "")
    assert "n33" in " ".join(verdict.details)


def test_an_overrun_that_the_plan_did_not_cause_does_not_block_a_reduction() -> None:
    """A mesh already over its control-traffic budget must still be fixable.

    Without the comparison, an arm that had once applied a 2.0x plan (the ablation, by
    construction) could never apply anything again -- including the plan that brings
    the overhead back down -- and H4 would be measuring a deadlock.
    """
    simulation = grid_run()
    for node_id in simulation.network.node_ids():
        simulation.network.set_ogm_interval(node_id, 0.5)  # 2.0x, over the 1.5x budget

    _, relax = check(
        simulation, [Action(ActionKind.SET_OGM_INTERVAL, "*", 1.0, "back to default")]
    )
    assert relax.approved, relax.violations

    _, worse = check(
        simulation, [Action(ActionKind.SET_OGM_INTERVAL, "n11", 0.5, "no change at all")]
    )
    # Already at 0.5 s, so this changes nothing and cannot be "more" over budget.
    assert Property.OVERHEAD_BUDGET.value not in worse.violations


def test_the_budget_still_blocks_a_plan_that_crosses_it() -> None:
    """The ordinary case has to keep working: inside the budget, it is absolute."""
    simulation = grid_run()
    _, verdict = check(
        simulation, [Action(ActionKind.SET_OGM_INTERVAL, "*", 0.5, "faster")]
    )
    assert not verdict.approved
    assert Property.OVERHEAD_BUDGET.value in verdict.violations


def test_the_replay_is_judged_against_a_replay_of_doing_nothing() -> None:
    """The twin's counterfactual.

    In S3 the node is still driving away while the twin runs, so a replay with no
    counterfactual would attribute its departure to whatever plan happened to be under
    test. Checked at the moment the walk is still in progress, which is exactly when a
    controller is woken.
    """
    scenario = get_scenario("S3")
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=110.0, seed=SEED),
        scenario.scheduled_events(),
    )
    simulation.run()
    _, verdict = check(simulation, [Action(ActionKind.SET_CHANNEL, "*", 6, "escape")])
    assert verdict.approved, verdict.violations
    assert verdict.twin is not None
