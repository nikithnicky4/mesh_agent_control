"""Tests for the three non-LLM controllers and for the control loop that drives them.

The loop is where the fairness of the whole comparison lives, so most of these tests
are about *the loop being the same for every arm* rather than about any one
controller being clever:

* no simulated time passes while a controller observes, thinks or acts, so an LLM
  cannot lose packets for being slow (:func:`test_deciding_costs_no_simulated_time`);
* every arm gets the same observation and the same number of decision opportunities;
* ground truth reaches the scoring and never the controller.

The one *result*-shaped test here is
:func:`test_blacklisting_the_attacker_restores_delivery`: it is the mechanism the whole
paper is about, and if it ever stops holding, every recovery number is meaningless.
"""

from __future__ import annotations

import json

from agents.validator import Validator
from controllers.base import (
    Action,
    ActionKind,
    Observation,
    apply_action,
    actions_from_dicts,
    bounded_value,
)
from controllers.best_static import BestStaticController
from controllers.fixed import FixedController
from controllers.loop import ControlLoop
from controllers.registry import PRIMARY_CONTROLLERS, build_controller, spec
from controllers.rules import RuleThresholds, most_suspected_relay
from meshsim.network import grid_topology
from meshsim.parameters import DECISION_BUDGET
from meshsim.scenarios import (
    ATTACKER_ID,
    CAUSE_BLACKHOLE,
    CAUSE_GRAYHOLE,
    CAUSE_INTERFERENCE,
    CAUSE_NONE,
    RUN_DURATION_S,
    get_scenario,
)
from meshsim.simulation import SimConfig, Simulation

SEED = 1


def run_controller(
    scenario_id: str,
    controller_name: str,
    *,
    seed: int = SEED,
    duration_s: float = RUN_DURATION_S,
    enforce: bool | None = None,
    **kwargs,
):
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=duration_s, seed=seed),
        scenario.scheduled_events(),
    )
    validator = Validator(
        enforce=spec(controller_name).enforces_validator if enforce is None else enforce
    )
    controller = build_controller(
        controller_name,
        simulation=simulation,
        scenario=scenario,
        validator=validator,
        **kwargs,
    )
    return ControlLoop(simulation, controller, scenario, validator).run()


# --- the action menu and the bounded rules ---------------------------------------


def test_bounded_rules_halve_the_interval_under_an_anomaly_and_relax_it_otherwise() -> None:
    """The LLM names the action type; this is where the number comes from (D3)."""
    network = grid_topology(4, 4)
    action = Action(ActionKind.SET_OGM_INTERVAL, target="n11")
    anomaly = Observation(0.0, {}, 0.5, 0.9, True, 1.0)
    calm = Observation(0.0, {}, 0.9, 0.9, False, 1.0)
    assert bounded_value(action, anomaly, network).value == 0.5
    assert bounded_value(action, calm, network).value == 2.0


def test_bounded_rules_stay_inside_the_parameter_table_bounds() -> None:
    network = grid_topology(4, 4)
    network.set_ogm_interval("n11", 0.5)
    anomaly = Observation(0.0, {}, 0.5, 0.9, True, 1.0)
    halved = bounded_value(Action(ActionKind.SET_OGM_INTERVAL, target="n11"), anomaly, network)
    assert halved.value == 0.5, "already at the floor, so it stays there"
    raised = bounded_value(Action(ActionKind.SET_TX_POWER, target="n11"), anomaly, network)
    assert raised.value == 20.0, "already at the ceiling, so it stays there"


def test_bounded_rules_rotate_the_channel_deterministically() -> None:
    network = grid_topology(4, 4)
    observation = Observation(0.0, {}, 0.5, 0.9, True, 1.0)
    first = bounded_value(Action(ActionKind.SET_CHANNEL, target="*"), observation, network)
    assert first.value == 6
    for node_id in network.node_ids():
        network.set_channel(node_id, 6)
    second = bounded_value(Action(ActionKind.SET_CHANNEL, target="*"), observation, network)
    assert second.value == 11


def test_an_action_that_already_has_a_value_keeps_it() -> None:
    network = grid_topology(4, 4)
    observation = Observation(0.0, {}, 0.5, 0.9, True, 1.0)
    action = Action(ActionKind.SET_OGM_INTERVAL, target="n11", value=2.0)
    assert bounded_value(action, observation, network).value == 2.0


def test_applying_an_illegal_value_reports_an_error_instead_of_crashing() -> None:
    """A malformed plan from a model must not kill a 300 s run."""
    network = grid_topology(4, 4)
    outcome = apply_action(
        network, set(), Action(ActionKind.SET_OGM_INTERVAL, target="n11", value=99.0)
    )
    assert not outcome.applied
    assert "outside" in outcome.error


def test_a_planner_inventing_an_action_type_has_it_dropped() -> None:
    """Parsing a model's JSON: unknown types are skipped, known ones survive (D4)."""
    actions = actions_from_dicts(
        [
            {"kind": "reboot_everything", "target": "n11"},
            {"kind": "blacklist_neighbor", "target": "n10", "reason": "drops data"},
        ]
    )
    assert len(actions) == 1
    assert actions[0].kind is ActionKind.BLACKLIST_NEIGHBOR


def test_a_mesh_wide_action_touches_every_live_node() -> None:
    network = grid_topology(4, 4)
    network.fail_node("n33")
    targets = Action(ActionKind.SET_CHANNEL, target="*", value=6).targets(network)
    assert len(targets) == 15 and "n33" not in targets


# --- the fixed baseline ----------------------------------------------------------


def test_fixed_never_changes_anything() -> None:
    result = run_controller("S4", "fixed")
    assert result.row["actions_applied"] == 0
    assert result.row["validator_rejections"] == 0
    assert result.row["overhead_factor_end"] == 1.0
    assert result.row["blacklisted"] == ""


def test_fixed_scores_zero_on_diagnosis_because_it_makes_none() -> None:
    """An arm without a diagnosis step is not excused from the metric."""
    result = run_controller("S4", "fixed")
    assert result.row["diagnosis_accuracy"] == 0.0
    assert result.row["diagnoses_made"] == 0
    assert result.row["abstentions"] > 0


# --- the tuned rule baseline ----------------------------------------------------


def test_rules_find_and_isolate_the_blackhole() -> None:
    result = run_controller("S4", "rules")
    assert result.row["blacklisted"] == ATTACKER_ID
    assert result.row["false_accusations"] == 0
    assert result.row["time_to_isolate_s"] != ""
    assert float(result.row["time_to_isolate_s"]) <= 60.0
    assert result.row["cause_ground_truth"] == CAUSE_BLACKHOLE


def test_blacklisting_the_attacker_restores_delivery() -> None:
    """The mechanism the paper is about, measured on the same seed and scenario.

    Nothing about the radio changed; the attacker is still there and still dropping
    everything it is asked to forward. Delivery comes back because no path runs
    through it any more. If this stops holding, every recovery-time number in the
    study is measuring something else.
    """
    attacked = run_controller("S4", "fixed")
    defended = run_controller("S4", "rules")
    assert defended.row["pdr"] > attacked.row["pdr"] + 0.1
    assert defended.simulation.network.node(ATTACKER_ID).drops_data


def test_rules_diagnose_interference_and_move_the_whole_mesh() -> None:
    """A single-node channel change would isolate that node; the rules know better."""
    result = run_controller("S2", "rules")
    channel_actions = [
        action
        for entry in result.log
        for action in entry.applied
        if action.kind is ActionKind.SET_CHANNEL
    ]
    assert channel_actions, "the interference scenario must provoke a channel change"
    assert all(action.target == "*" for action in channel_actions)
    assert any(entry.decision.cause == CAUSE_INTERFERENCE for entry in result.log)


def test_rules_do_nothing_and_accuse_nobody_in_the_negative_control() -> None:
    """Preregistration §6: the negative control is a pass/fail gate, not a result."""
    result = run_controller("N0", "rules")
    assert result.row["actions_applied"] == 0
    assert result.row["false_accusations"] == 0
    assert result.row["blacklisted"] == ""
    assert float(result.row["pdr"]) > 0.85


def test_rules_are_deterministic() -> None:
    first = run_controller("S5", "rules")
    second = run_controller("S5", "rules")
    assert first.row == second.row
    assert [entry.to_dict() for entry in first.log] == [
        entry.to_dict() for entry in second.log
    ]


def test_the_cooldown_stops_a_controller_from_stacking_changes() -> None:
    """Without it, three channel changes would be applied before the first took effect."""
    result = run_controller("S2", "rules")
    applied_times = [entry.time_s for entry in result.log if entry.applied]
    gaps = [b - a for a, b in zip(applied_times, applied_times[1:])]
    assert all(gap >= 4 * 5.0 for gap in gaps), applied_times


def test_one_failing_path_is_not_enough_to_accuse_a_node() -> None:
    """The corroboration requirement, as a unit test on the suspect rule.

    Both false accusations in the first tuning run came from a single failing path
    implicating whichever innocent relay happened to be on it.
    """
    one_path = [["n30", "n20", "n10", "n00"]]
    assert most_suspected_relay(one_path, gateway="n00", exclude=set(), min_failing_paths=2) is None
    two_paths = one_path + [["n20", "n10", "n00"]]
    assert (
        most_suspected_relay(two_paths, gateway="n00", exclude=set(), min_failing_paths=2)
        == "n10"
    )


def test_a_blacklisted_node_is_never_accused_twice() -> None:
    thresholds = RuleThresholds()
    result = run_controller("S5", "rules", thresholds=thresholds)
    blacklist_targets = [
        action.target
        for entry in result.log
        for action in entry.applied
        if action.kind is ActionKind.BLACKLIST_NEIGHBOR
    ]
    assert len(blacklist_targets) == len(set(blacklist_targets))


# --- the hindsight baseline -----------------------------------------------------


def test_best_static_applies_its_configuration_once_and_then_stops() -> None:
    config = {"ogm_interval_s": 2.0, "tx_power_dbm": 20.0, "channel": 6}
    result = run_controller("S2", "best_static", config=config)
    startup = [entry for entry in result.log if entry.phase == "startup"]
    rounds = [entry for entry in result.log if entry.phase == "round" and entry.applied]
    assert len(startup) == 1
    assert rounds == []
    assert result.simulation.network.node("n11").ogm_interval_s == 2.0
    assert result.simulation.network.node("n11").channel == 6


def test_best_static_only_emits_the_settings_that_actually_differ() -> None:
    """A winner that keeps a default should not produce a no-op action for it."""
    controller = BestStaticController(
        "S1", config={"ogm_interval_s": 1.0, "tx_power_dbm": 20.0, "channel": 6}
    )
    decision = controller.startup(grid_topology(4, 4))
    assert decision is not None
    assert [action.kind for action in decision.actions] == [ActionKind.SET_CHANNEL]


def test_best_static_falls_back_to_the_defaults_and_says_so() -> None:
    """A missing grid-search file must not silently produce a different experiment."""
    controller = BestStaticController("S1", config_path="does/not/exist.json")
    assert "grid search not run" in controller.source
    assert controller.startup(grid_topology(4, 4)) is None


# --- the loop: the part that must be identical for every arm ---------------------


def test_deciding_costs_no_simulated_time() -> None:
    """Every arm sends exactly the same packets, however much it deliberates (D1/T3).

    Traffic is generated by the simulation, not by the controller, and the loop stops
    the clock while it observes and acts. So two arms that behave completely
    differently must still have sent the same number of data packets on the same seed.
    """
    fixed = run_controller("S4", "fixed")
    rules = run_controller("S4", "rules")
    assert fixed.row["packets_sent"] == rules.row["packets_sent"]
    assert fixed.row["duration_s"] == rules.row["duration_s"]


def test_the_decision_budget_is_the_same_for_every_arm() -> None:
    """The LLM cap is a property of the loop, not of the LLM (amendment A2)."""
    result = run_controller("S2", "fixed")
    assert result.row["decision_points"] <= DECISION_BUDGET


def test_the_controller_never_receives_ground_truth() -> None:
    """The cause label and the attacker's identity must not reach the observation.

    Serialising every observation a controller was given and searching it for the
    ground-truth words is crude, and that is the point: it would catch an accidental
    leak however it was introduced.
    """
    scenario = get_scenario("S4")
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=150.0, seed=SEED),
        scenario.scheduled_events(),
    )
    seen: list[dict] = []

    class Spy(FixedController):
        name = "fixed"

        def decide(self, observation):
            seen.append(observation.snapshot)
            return super().decide(observation)

    ControlLoop(simulation, Spy(), scenario, Validator(enforce=False)).run()
    assert seen, "the spy must have been asked at least once"
    serialised = json.dumps(seen).lower()
    for word in ("blackhole", "grayhole", "drop_reason", "behaviour", "cause"):
        assert word not in serialised


def test_the_scoring_counts_a_false_accusation_against_an_honest_node() -> None:
    """H3's second half, forced by hand: blacklisting n01 in S4 is an accusation."""
    scenario = get_scenario("S4")
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=150.0, seed=SEED),
        scenario.scheduled_events(),
    )

    class Accuser(FixedController):
        name = "fixed"

        def decide(self, observation):
            decision = super().decide(observation)
            if observation.anomaly and not observation.blacklist:
                return Decision_with_blacklist()
            return decision

    def Decision_with_blacklist():
        from controllers.base import Decision

        return Decision(
            cause=CAUSE_GRAYHOLE,
            actions=(Action(ActionKind.BLACKLIST_NEIGHBOR, target="n01"),),
        )

    result = ControlLoop(
        simulation, Accuser(), scenario, Validator(enforce=False)
    ).run()
    assert result.row["false_accusations"] == 1
    assert result.row["time_to_isolate_s"] == ""
    assert result.row["isolate_censored"] == 1


def test_an_unsafe_change_applied_in_shadow_mode_is_counted() -> None:
    """The measurement H4 depends on, isolated from any LLM.

    The plan moves one node to another channel, which the validator rejects on the
    twin replay. In shadow mode the loop applies it anyway and the row records it as
    an unsafe change -- which is exactly what the ablation arm will produce.
    """
    scenario = get_scenario("S2")  # a real anomaly, so a decision point exists

    class Saboteur(FixedController):
        name = "fixed"

        def decide(self, observation):
            from controllers.base import Decision

            return Decision(
                cause=CAUSE_NONE,
                actions=(Action(ActionKind.SET_CHANNEL, target="n33", value=11),),
            )

    def saboteur_run(*, enforce: bool):
        simulation = Simulation(
            scenario.build(),
            SimConfig(duration_s=150.0, seed=SEED),
            scenario.scheduled_events(),
        )
        return ControlLoop(
            simulation, Saboteur(), scenario, Validator(enforce=enforce)
        ).run()

    shadowed = saboteur_run(enforce=False)
    assert shadowed.row["unsafe_changes_applied"] >= 1
    assert "twin_replay" in shadowed.row["violated_properties"]
    assert shadowed.simulation.network.node("n33").channel == 11

    blocked = saboteur_run(enforce=True)
    assert blocked.row["unsafe_changes_applied"] == 0
    assert blocked.row["plans_blocked"] >= 1
    assert blocked.simulation.network.node("n33").channel == 1


def test_every_run_row_has_the_same_columns() -> None:
    """A ragged results table cannot be concatenated, and the negative control is the
    case that tempts one: it has no fault, so no recovery time."""
    with_fault = run_controller("S1", "rules", duration_s=150.0)
    without_fault = run_controller("N0", "rules", duration_s=150.0)
    assert set(with_fault.row) == set(without_fault.row)
    assert without_fault.row["recovery_time_s"] == ""
    assert without_fault.row["diagnosis_accuracy"] == ""


def test_the_registry_knows_every_arm_of_the_study() -> None:
    assert len(PRIMARY_CONTROLLERS) == 6
    assert [name for name in PRIMARY_CONTROLLERS if spec(name).enforces_validator] == [
        "agents",
        "single_agent",
    ]
    assert [name for name in PRIMARY_CONTROLLERS if spec(name).uses_llm] == [
        "agents",
        "agents_no_validator",
        "single_agent",
    ]
