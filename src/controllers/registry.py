"""One name per arm of the study, and one place that builds it.

The six controllers of the project plan:

``fixed``                defaults, never changed (baseline 1)
``rules``                tuned threshold rules (baseline 2)
``best_static``          hindsight-optimal static configuration (baseline 3, ceiling)
``agents``               monitor + planner + enforcing validator (ours)
``agents_no_validator``  the same, with the validator in shadow mode (ablation for H4)
``single_agent``         one LLM doing diagnosis and planning in one call (ablation)

Who may block a plan
--------------------
``enforces_validator`` is part of the arm's definition, not a command-line option, so
no run can accidentally be produced with the wrong safety setting. The validator is
*attached* to every arm and always records a verdict (shadow mode); it only *blocks*
for the agent arms. For the baselines that is deliberate: the paper reports how many
unsafe changes the tuned rules would have applied, which can only be measured if they
are allowed to apply them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from controllers.base import Controller
from controllers.best_static import BestStaticController
from controllers.fixed import FixedController
from controllers.rules import RulesController
from meshsim.scenarios import Scenario
from meshsim.simulation import Simulation


@dataclass(frozen=True)
class ControllerSpec:
    """What an arm of the study is: a name, a validator mode, and a cost class."""

    name: str
    enforces_validator: bool
    uses_llm: bool
    description: str


SPECS: dict[str, ControllerSpec] = {
    "fixed": ControllerSpec(
        "fixed", False, False, "defaults, never changed"
    ),
    "rules": ControllerSpec(
        "rules", False, False, "tuned threshold rules over the same telemetry"
    ),
    "best_static": ControllerSpec(
        "best_static", False, False, "hindsight-optimal static configuration"
    ),
    "agents": ControllerSpec(
        "agents", True, True, "monitor + planner + enforcing validator"
    ),
    "agents_no_validator": ControllerSpec(
        "agents_no_validator", False, True, "ablation: validator in shadow mode"
    ),
    "single_agent": ControllerSpec(
        "single_agent", True, True, "ablation: one LLM diagnoses and plans in one call"
    ),
    # The decentralised arm (amendment A11). `enforces_validator` is False because it
    # does not use the *centralised* validator at all: it is judged by the local
    # validator in `agents.local_validator`, which is part of the arm itself and is
    # always enforcing. Attaching the mesh-wide validator in shadow mode would record
    # verdicts about a global view no node has.
    "agents_local": ControllerSpec(
        "agents_local", False, True, "decentralised: one agent per node, no coordinator"
    ),
}

#: The confirmatory arms, in the order the paper reports them.
PRIMARY_CONTROLLERS: tuple[str, ...] = (
    "fixed",
    "rules",
    "best_static",
    "agents",
    "agents_no_validator",
    "single_agent",
)

#: The decentralised arms, reported separately from the confirmatory six.
DECENTRALISED_CONTROLLERS: tuple[str, ...] = ("agents_local",)

#: The arms that need no LLM: they can run at any time, for free, in any quantity.
OFFLINE_CONTROLLERS: tuple[str, ...] = ("fixed", "rules", "best_static")


def spec(name: str) -> ControllerSpec:
    try:
        return SPECS[name]
    except KeyError:
        raise KeyError(f"unknown controller {name!r}; known: {sorted(SPECS)}") from None


def build_controller(
    name: str,
    *,
    simulation: Simulation,
    scenario: Scenario,
    validator: Any = None,
    **kwargs: Any,
) -> Controller:
    """Construct one arm of the study for one run.

    The agent arms are built by :mod:`agents.controller`, which is imported lazily:
    the baselines must stay runnable on a machine with no LLM configured at all.

    ``validator`` is the one the control loop will use. The two-agent arms need it
    *before* they answer, because a rejected plan goes back to the planner with the
    validator's reason (amendment A4); passing the loop's own instance is what
    guarantees the planner is revising against the rule that will actually judge it.
    The baselines ignore it: they never see a verdict.
    """
    spec(name)  # fail fast on a typo in a run matrix
    if name == "fixed":
        return FixedController()
    if name == "rules":
        return RulesController(simulation.network, **kwargs)
    if name == "best_static":
        return BestStaticController(scenario.id, **kwargs)

    from agents.controller import build_agent_controller

    return build_agent_controller(
        name,
        simulation=simulation,
        scenario=scenario,
        validator=validator,
        **kwargs,
    )
