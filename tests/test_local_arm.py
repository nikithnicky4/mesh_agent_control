"""End-to-end tests for the decentralised arm, on the mock backend.

These are the pipeline check: that `agents_local` runs a whole scenario, that its
blacklists are genuinely local, and that the local validator refuses what plan
section 4.3 says it must. They say nothing about H5 -- the mock is a deterministic
heuristic, not a model.
"""

from __future__ import annotations

import pytest

from agents.local_validator import validate_local_action
from controllers.base import Action, ActionKind
from agents.validator import Validator
from controllers.registry import build_controller, spec
from controllers.loop import ControlLoop
from meshsim.scenarios import get_scenario
from meshsim.simulation import SimConfig, Simulation

SEED = 1


def run_local_arm(scenario_id: str, *, duration_s: float = 300.0, seed: int = SEED):
    scenario = get_scenario(scenario_id)
    simulation = Simulation(
        scenario.build(), SimConfig(duration_s=duration_s, seed=seed),
        scenario.scheduled_events(),
    )
    controller = build_controller(
        "agents_local", simulation=simulation, scenario=scenario, logger=None
    )
    # Shadow mode, as the registry declares for this arm: the mesh-wide validator
    # records a verdict but never blocks, because the local validator inside the arm
    # is the one that judges a local action.
    validator = Validator(enforce=spec("agents_local").enforces_validator)
    loop = ControlLoop(
        simulation=simulation,
        controller=controller,
        scenario=scenario,
        validator=validator,
    )
    result = loop.run()
    return simulation, controller, result.row


# --- the arm exists and is declared correctly ------------------------------------


def test_the_arm_is_registered_and_does_not_use_the_central_validator() -> None:
    s = spec("agents_local")
    assert s.uses_llm is True
    assert s.enforces_validator is False  # it has its own local validator


# --- it runs end to end ----------------------------------------------------------


def test_the_local_arm_completes_a_blackhole_run(monkeypatch) -> None:
    monkeypatch.setenv("LLM_BACKEND", "mock")
    simulation, controller, row = run_local_arm("S4")
    assert row["pdr"] > 0.0
    assert row["decision_points"] > 0
    assert row["llm_calls"] > 0
    # No crash path: the target check of plan section 4.3 is what ended 7 of the 420
    # centralised runs, and nothing here may die of a malformed target.
    assert row.get("apply_errors", 0) == 0


def test_the_local_arm_completes_the_negative_control_without_acting(monkeypatch) -> None:
    """N0 has no fault, so no node's own probes fail and nobody should spend a call."""
    monkeypatch.setenv("LLM_BACKEND", "mock")
    simulation, controller, row = run_local_arm("N0")
    assert row["llm_calls"] == 0
    assert row["actions_applied"] == 0
    assert simulation.local_blacklist == {}


# --- the blacklists are local ----------------------------------------------------

def test_blacklists_land_in_the_per_node_table_and_not_the_global_one(
    monkeypatch,
) -> None:
    """The architectural claim: a local decision never becomes a mesh-wide one."""
    monkeypatch.setenv("LLM_BACKEND", "mock")
    simulation, controller, row = run_local_arm("S4")
    assert simulation.local_blacklist, "the mock should have blacklisted something"
    assert simulation.blacklist == set(), "nothing may reach the global blacklist"
    # Every entry is a node banning one of its own one-hop neighbours.
    for owner, banned in simulation.local_blacklist.items():
        assert owner in simulation.network.node_ids()
        for target in banned:
            assert target != owner
            assert target in simulation.network.node_ids()


def test_a_node_only_ever_bans_a_real_neighbour(monkeypatch) -> None:
    monkeypatch.setenv("LLM_BACKEND", "mock")
    simulation, controller, row = run_local_arm("S5")
    for owner, banned in simulation.local_blacklist.items():
        neighbours = set(simulation.network.graph.neighbors(owner))
        assert banned <= neighbours, f"{owner} banned a non-neighbour: {banned - neighbours}"


# --- the local validator refuses what it must ------------------------------------


@pytest.fixture
def view() -> dict:
    return {
        "me": "n11",
        "gateway": "n00",
        "my_next_hop": "n10",
        "my_blacklist": [],
        "neighbours": [
            {"id": "n10", "my_tq_to_them": 1.0, "they_advertise_path_tq": 1.0},
            {"id": "n12", "my_tq_to_them": 0.9, "they_advertise_path_tq": 0.88},
        ],
        "my_probes": [{"dst": "n00", "probes_sent": 5, "delivered": 0}],
    }


@pytest.mark.parametrize(
    "action, expected_check",
    [
        (Action(ActionKind.BLACKLIST_NEIGHBOR, "n11"), "target"),      # itself
        (Action(ActionKind.BLACKLIST_NEIGHBOR, "n00"), "target"),      # the gateway
        (Action(ActionKind.BLACKLIST_NEIGHBOR, "n33"), "target"),      # not a neighbour
        (Action(ActionKind.BLACKLIST_NEIGHBOR, "n10,n12"), "target"),  # the 7-crash bug
        (Action(ActionKind.BLACKLIST_NEIGHBOR, "*"), "target"),        # mesh-wide
        (Action(ActionKind.SET_CHANNEL, "n10"), "target"),             # self-only kind
        (Action(ActionKind.SET_TX_POWER, "n12"), "target"),            # self-only kind
    ],
)
def test_the_local_validator_refuses_illegal_targets(action, expected_check, view) -> None:
    verdict = validate_local_action(action, view)
    assert not verdict
    assert verdict.check == expected_check


def test_the_local_validator_allows_banning_my_failing_next_hop(view) -> None:
    verdict = validate_local_action(Action(ActionKind.BLACKLIST_NEIGHBOR, "n10"), view)
    assert verdict, verdict.reason


def test_the_local_validator_refuses_to_leave_me_without_a_route(view) -> None:
    """Check 6: banning my last usable neighbour is refused."""
    view["neighbours"] = [
        {"id": "n10", "my_tq_to_them": 1.0, "they_advertise_path_tq": 1.0}
    ]
    verdict = validate_local_action(Action(ActionKind.BLACKLIST_NEIGHBOR, "n10"), view)
    assert not verdict
    assert verdict.check == "keeps_route"


def test_the_local_validator_refuses_a_second_change_in_one_round(view) -> None:
    verdict = validate_local_action(
        Action(ActionKind.BLACKLIST_NEIGHBOR, "n10"), view, changes_this_round=1
    )
    assert not verdict
    assert verdict.check == "budget"


def test_no_action_is_always_approved(view) -> None:
    assert validate_local_action(Action(ActionKind.NO_ACTION), view)
