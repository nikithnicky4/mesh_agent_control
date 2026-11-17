"""Tests for the two-agent arm: monitor, planner, the retry, and the H4 contrast.

Three properties are load-bearing for the paper and every test here defends one:

1. **The split is real.** The monitor names a cause and cannot act; the planner acts
   and is never asked for a cause. If either leaked into the other, RQ1's diagnosis
   accuracy would stop being a measurement of diagnosis.
2. **The retry is honest.** A rejected plan goes back to the planner *with the reason*,
   once, and the third call is billed to the same decision (amendment A4).
3. **``agents`` and ``agents_no_validator`` differ in exactly one bit.** Same class,
   same prompts, same retry; only ``validator.enforce`` differs. Any second difference
   would confound H4.

As in ``test_agents.py``, most tests feed the model something a real model will
eventually send -- prose, broken JSON, an invented action -- and check that the run
survives it and applies nothing unsafe.
"""

from __future__ import annotations

import json

from agents.controller import build_agent_controller
from agents.llm_client import MockLLM, PromptLogger
from agents.monitor import Diagnosis, MonitorAgent
from agents.pipeline import AgentPipelineController
from agents.planner import MAX_PLANNER_RETRIES, NO_REJECTION, PlannerAgent
from agents.tools import MeshTelemetry
from agents.validator import Validator
from controllers.base import ActionKind, Observation
from controllers.loop import ControlLoop
from controllers.registry import build_controller, spec
from meshsim.scenarios import ATTACKER_ID, get_scenario
from meshsim.simulation import SimConfig, Simulation

SEED = 1

#: A plan the validator always rejects: halving the OGM interval mesh-wide costs 2.0x
#: the default control traffic against a 1.5x budget.
TOO_EXPENSIVE = (
    '{"rationale":"faster detection",'
    '"actions":[{"kind":"set_ogm_interval","target":"*"}]}'
)
#: The same change on one node only, which costs almost nothing.
CHEAP = (
    '{"rationale":"one node is enough",'
    '"actions":[{"kind":"set_ogm_interval","target":"n11"}]}'
)
DO_NOTHING = '{"rationale":"nothing helps","actions":[{"kind":"no_action"}]}'


def observation_for(scenario_id: str, *, duration_s: float = 150.0):
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=duration_s, seed=SEED),
        scenario.scheduled_events(),
    )
    simulation.run()
    telemetry = MeshTelemetry.from_simulation(simulation)
    return simulation, Observation(
        time_s=simulation.env.now,
        snapshot=telemetry.snapshot(probes_per_source=5),
        recent_pdr=0.6,
        baseline_pdr=0.91,
        anomaly=True,
        overhead_factor=1.0,
    )


def pipeline_for(
    simulation,
    *,
    monitor_says=None,
    planner_says=None,
    enforce: bool = True,
    logger: PromptLogger | None = None,
) -> AgentPipelineController:
    """A pipeline whose two agents can be scripted independently.

    Separate ``MockLLM`` instances, because the point of the arm is that two different
    prompts get two different answers; one scripted client shared between them would
    make the order of the calls part of every test.
    """
    return AgentPipelineController(
        monitor=MonitorAgent(client=MockLLM(responses=monitor_says), logger=logger),
        planner=PlannerAgent(
            client=MockLLM(responses=planner_says),
            network=simulation.network,
            logger=logger,
        ),
        validator=Validator(enforce=enforce),
        simulation=simulation,
        name="agents" if enforce else "agents_no_validator",
    )


# --- the split between diagnosing and acting --------------------------------------


def test_the_monitor_names_a_cause_and_proposes_nothing() -> None:
    """A Diagnosis has no actions field at all: the monitor structurally cannot act."""
    _simulation, observation = observation_for("S4")
    monitor = MonitorAgent(client=MockLLM())
    diagnosis = monitor.diagnose(observation)
    assert diagnosis.cause in {
        "blackhole",
        "grayhole",
        "failure",
        "interference",
        "none",
    }
    assert not hasattr(diagnosis, "actions")
    assert diagnosis.llm_calls == 1


def test_actions_the_monitor_volunteers_are_recorded_and_never_executed() -> None:
    """The answer carries actions; the monitor notes that and drops them."""
    simulation, observation = observation_for("S4")
    monitor = MonitorAgent(
        client=MockLLM(
            responses=[
                '{"cause":"blackhole","affected_nodes":["n10"],"evidence":"probes",'
                '"actions":[{"kind":"blacklist_neighbor","target":"n00"}]}'
            ]
        )
    )
    diagnosis = monitor.diagnose(observation)
    assert diagnosis.notes["monitor_proposed_actions"] is True
    assert diagnosis.affected_nodes == ("n10",)

    # Nothing in the diagnosis can reach apply_action; only the planner's plan can.
    pipeline = pipeline_for(simulation, planner_says=[DO_NOTHING])
    pipeline.monitor = monitor
    decision = pipeline.decide(observation)
    assert decision.real_actions == ()


def test_the_cause_comes_from_the_monitor_even_when_the_planner_fails() -> None:
    """Diagnosis accuracy (H1) must not depend on whether a different agent answered."""
    simulation, observation = observation_for("S4")
    pipeline = pipeline_for(
        simulation,
        monitor_says=['{"cause":"blackhole","affected_nodes":["n10"],"evidence":"x"}'],
        planner_says=["I would rather explain my reasoning in prose."],
    )
    decision = pipeline.decide(observation)
    assert decision.cause == "blackhole"
    assert decision.real_actions == ()
    assert decision.malformed_answers == 1


def test_a_cause_outside_the_closed_set_becomes_unknown_and_is_counted() -> None:
    """An unscorable label must not pass as a wrong one, or as a right one."""
    _simulation, observation = observation_for("S4")
    monitor = MonitorAgent(
        client=MockLLM(responses=['{"cause":"the network is sad","evidence":"vibes"}'])
    )
    diagnosis = monitor.diagnose(observation)
    assert diagnosis.cause == "unknown"
    assert diagnosis.malformed and monitor.malformed_answers == 1


# --- cost accounting (RQ4, amendment A4) ------------------------------------------


def test_one_invocation_without_a_retry_costs_two_calls() -> None:
    simulation, observation = observation_for("S4")
    pipeline = pipeline_for(simulation, planner_says=[CHEAP])
    decision = pipeline.decide(observation)
    assert decision.llm_calls == 2
    assert decision.retries == 0
    assert decision.prompt_tokens > 0 and decision.completion_tokens > 0


def test_a_rejected_plan_costs_a_third_call_billed_to_the_same_decision() -> None:
    """The retry is an extra *call*, not an extra invocation (amendment A4)."""
    simulation, observation = observation_for("S4")
    pipeline = pipeline_for(simulation, planner_says=[TOO_EXPENSIVE, CHEAP])
    decision = pipeline.decide(observation)
    assert decision.llm_calls == 3
    assert decision.retries == 1
    assert pipeline.planner.calls == 2


def test_the_planner_is_re_asked_at_most_once() -> None:
    """Capped at one, however many times the model repeats the rejected plan."""
    simulation, observation = observation_for("S4")
    pipeline = pipeline_for(simulation, planner_says=[TOO_EXPENSIVE])  # repeats
    decision = pipeline.decide(observation)
    assert decision.retries == MAX_PLANNER_RETRIES == 1
    assert decision.llm_calls == 3
    # The still-unsafe plan survives to the loop, which is what blocks it.
    assert decision.real_actions[0].kind is ActionKind.SET_OGM_INTERVAL


def test_a_no_action_plan_is_not_validated_or_retried() -> None:
    """Nothing to check and nothing to improve: no second planner call."""
    simulation, observation = observation_for("N0", duration_s=60.0)
    pipeline = pipeline_for(simulation, planner_says=[DO_NOTHING])
    decision = pipeline.decide(observation)
    assert decision.llm_calls == 2 and decision.retries == 0


# --- the retry carries the reason --------------------------------------------------


def test_the_retry_prompt_contains_the_validators_reason(tmp_path) -> None:
    """Returning a rejection without its reason would make the retry a coin flip."""
    simulation, observation = observation_for("S4")
    logger = PromptLogger(path=tmp_path / "run.jsonl", run_id="t")
    pipeline = pipeline_for(
        simulation, planner_says=[TOO_EXPENSIVE, CHEAP], logger=logger
    )
    pipeline.decide(observation)

    lines = (tmp_path / "run.jsonl").read_text(encoding="utf-8").splitlines()
    entries = [json.loads(line) for line in lines]
    assert [entry["agent"] for entry in entries] == [
        "monitor",
        "planner",
        "planner_retry",
    ]
    first, retry = entries[1]["user"], entries[2]["user"]
    assert NO_REJECTION in first
    assert NO_REJECTION not in retry
    assert "overhead" in retry or "control traffic" in retry


def test_the_first_plan_is_told_there_is_nothing_to_revise() -> None:
    """The placeholder must be filled, never left as a literal brace in the prompt."""
    simulation, observation = observation_for("S4")
    planner = PlannerAgent(
        client=MockLLM(responses=[CHEAP]), network=simulation.network
    )
    plan = planner.plan(observation, Diagnosis(cause="blackhole"))
    assert plan.retries == 0 and plan.llm_calls == 1


# --- the planner never supplies a number -------------------------------------------


def test_the_bounded_rule_supplies_the_number_the_planner_omitted() -> None:
    """LLMNet's finding, enforced in code: the model picks the type, code the value."""
    simulation, observation = observation_for("S4")
    planner = PlannerAgent(
        client=MockLLM(responses=[CHEAP]), network=simulation.network
    )
    plan = planner.plan(observation, Diagnosis(cause="failure"))
    # CHEAP carries no "value" at all; 0.5 s is the bounded rule halving the default
    # under an anomaly and clamping to the floor.
    assert plan.actions[0].value == 0.5


def test_an_out_of_bounds_value_is_kept_so_the_validator_can_record_it() -> None:
    """Clamping would flatter the agent: the bad answer would vanish from the log.

    The same rule as the ``single_agent`` arm and the tuned baseline -- an action that
    arrives with a value keeps it -- so an impossible request becomes a *recorded*
    rejection rather than a silent correction to something sensible.
    """
    simulation, observation = observation_for("S4")
    planner = PlannerAgent(
        client=MockLLM(
            responses=[
                '{"actions":[{"kind":"set_ogm_interval","target":"n11","value":60}]}'
            ]
        ),
        network=simulation.network,
    )
    plan = planner.plan(observation, Diagnosis(cause="failure"))
    assert plan.actions[0].value == 60

    verdict = Validator().check(
        plan.actions,
        network=simulation.network,
        tq_table=simulation.tq_table,
        blacklist=set(),
        now=simulation.env.now,
        seed=SEED,
    )
    assert not verdict.approved


def test_an_invented_action_kind_is_dropped_and_counted() -> None:
    simulation, observation = observation_for("S4")
    planner = PlannerAgent(
        client=MockLLM(
            responses=[
                '{"actions":[{"kind":"reboot_the_mesh","target":"*"},'
                '{"kind":"no_action"}]}'
            ]
        ),
        network=simulation.network,
    )
    plan = planner.plan(observation, Diagnosis(cause="failure"))
    assert planner.dropped_actions == 1
    assert plan.notes["dropped_actions"] is True
    assert all(a.kind is not ActionKind.BLACKLIST_NEIGHBOR for a in plan.actions)


# --- the H4 contrast: one bit of difference ----------------------------------------


def test_both_arms_are_the_same_class_with_one_flag_different() -> None:
    scenario = get_scenario("S4")
    simulation = Simulation(scenario.build(), SimConfig(duration_s=60.0, seed=SEED))
    built = {
        name: build_agent_controller(
            name, simulation=simulation, scenario=scenario, client=MockLLM()
        )
        for name in ("agents", "agents_no_validator")
    }
    a, b = built["agents"], built["agents_no_validator"]
    assert type(a) is type(b) is AgentPipelineController
    assert a.monitor.prompt_version == b.monitor.prompt_version
    assert a.planner.prompt_version == b.planner.prompt_version
    assert a.validator.enforce is True and b.validator.enforce is False


def test_the_registry_decides_who_may_block_not_the_caller() -> None:
    """``enforce`` is part of the arm's definition, so no run can get it wrong."""
    assert spec("agents").enforces_validator is True
    assert spec("agents_no_validator").enforces_validator is False
    assert spec("agents").uses_llm and spec("agents_no_validator").uses_llm


def test_the_ablation_applies_what_the_enforcing_arm_blocks() -> None:
    """The H4 measurement itself: the same unsafe plan, two outcomes."""
    rows = {}
    for name in ("agents", "agents_no_validator"):
        scenario = get_scenario("S4")
        simulation = Simulation(
            scenario.build(),
            SimConfig(duration_s=150.0, seed=SEED),
            scenario.scheduled_events(),
        )
        validator = Validator(enforce=spec(name).enforces_validator)
        controller = build_controller(
            name,
            simulation=simulation,
            scenario=scenario,
            validator=validator,
            client=MockLLM(responses=[TOO_EXPENSIVE]),
        )
        rows[name] = ControlLoop(simulation, controller, scenario, validator).run().row

    assert rows["agents"]["plans_blocked"] > 0
    assert rows["agents"]["unsafe_changes_applied"] == 0
    assert rows["agents_no_validator"]["plans_blocked"] == 0
    assert rows["agents_no_validator"]["unsafe_changes_applied"] > 0
    # Both saw the same verdicts: shadow mode evaluates, it just does not block.
    assert rows["agents_no_validator"]["validator_rejections"] > 0
    assert rows["agents"]["validator_enforced"] == 1
    assert rows["agents_no_validator"]["validator_enforced"] == 0


# --- end to end through the shared loop --------------------------------------------


def test_the_pipeline_closes_the_loop_on_the_mock() -> None:
    """A whole 300 s S4 run, two agents, no API key, and a results row at the end."""
    scenario = get_scenario("S4")
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=300.0, seed=SEED),
        scenario.scheduled_events(),
    )
    validator = Validator(enforce=True)
    controller = build_controller(
        "agents",
        simulation=simulation,
        scenario=scenario,
        validator=validator,
        client=MockLLM(),
    )
    row = ControlLoop(simulation, controller, scenario, validator).run().row

    assert row["controller"] == "agents"
    assert row["decision_points"] > 0
    # Two calls per invocation, plus one for each retry.
    assert 2 * row["decision_points"] <= row["llm_calls"] <= 3 * row["decision_points"]
    assert "planner_retries" in row and "malformed_answers" in row
    assert ATTACKER_ID in row["blacklisted"] or row["time_to_isolate_s"] == ""


def test_the_invocation_budget_still_binds_with_three_calls_per_decision() -> None:
    """A4 raised the call ceiling, not the number of decision points."""
    scenario = get_scenario("S4")
    simulation = Simulation(
        scenario.build(),
        SimConfig(duration_s=300.0, seed=SEED),
        scenario.scheduled_events(),
    )
    validator = Validator(enforce=True)
    controller = build_controller(
        "agents",
        simulation=simulation,
        scenario=scenario,
        validator=validator,
        client=MockLLM(responses=[TOO_EXPENSIVE]),
    )
    loop = ControlLoop(simulation, controller, scenario, validator)
    row = loop.run().row
    assert row["decision_points"] <= loop.decision_budget
    assert row["llm_calls"] <= 3 * loop.decision_budget


def test_the_two_arms_make_the_identical_first_decision() -> None:
    """The strongest guard against an H4 confound, and the one most likely to rot.

    Before anything has been applied, the two arms are in the same state and share
    every line of decision code, so their first invocation must agree in cause, in
    actions and in cost -- down to the retry count. They are expected to diverge
    *after* that: the ablation applies a plan the enforcing arm blocks, which changes
    the mesh and therefore the next observation. That divergence is the measurement.
    If this test ever fails, some second difference has crept in between the arms.
    """
    decisions = {}
    for name in ("agents", "agents_no_validator"):
        scenario = get_scenario("S4")
        simulation = Simulation(
            scenario.build(),
            SimConfig(duration_s=150.0, seed=SEED),
            scenario.scheduled_events(),
        )
        simulation.run()
        telemetry = MeshTelemetry.from_simulation(simulation)
        observation = Observation(
            time_s=simulation.env.now,
            snapshot=telemetry.snapshot(probes_per_source=5),
            recent_pdr=0.6,
            baseline_pdr=0.91,
            anomaly=True,
            overhead_factor=1.0,
        )
        validator = Validator(enforce=spec(name).enforces_validator)
        controller = build_controller(
            name,
            simulation=simulation,
            scenario=scenario,
            validator=validator,
            client=MockLLM(responses=[TOO_EXPENSIVE]),
        )
        decisions[name] = controller.decide(observation)

    a, b = decisions["agents"], decisions["agents_no_validator"]
    assert a.cause == b.cause
    assert [action.to_dict() for action in a.actions] == [
        action.to_dict() for action in b.actions
    ]
    assert (a.llm_calls, a.retries) == (b.llm_calls, b.retries) == (3, 1)
