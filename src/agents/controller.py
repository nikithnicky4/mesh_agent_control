"""Builds the LLM-driven arms of the study, so the runner needs no LLM knowledge.

``controllers/registry.py`` calls :func:`build_agent_controller` lazily, which keeps
the three offline arms runnable on a machine with no model, no key and no network --
and keeps the import of ``openai`` out of the baselines entirely.

Which arms exist at which point of the plan:

``single_agent``         built here on D4: one call does diagnosis and planning.
``agents``              D5: monitor -> planner -> enforcing validator, with a
                        rejected plan returned to the planner with its reason.
``agents_no_validator``  D5: the same pipeline with the validator in shadow mode. The
                        difference between the two arms is *only* the ``enforce`` flag
                        of the validator the control loop builds (see the registry),
                        so H4 compares two arms that share every line of their
                        decision code. Anything else -- a separate prompt, a separate
                        class -- would confound the ablation.

A model is chosen only by environment variable (``LLM_BACKEND``, ``LLM_BASE_URL``,
``LLM_MODEL``), and the default is the offline mock, so no run can become a paid one
because a variable was forgotten.
"""

from __future__ import annotations

from typing import Any

from agents.llm_client import LLMClient, PromptLogger, build_llm_client, logger_for_run
from agents.single_agent import SingleAgentController
from controllers.base import Controller
from meshsim.scenarios import Scenario
from meshsim.simulation import Simulation

#: Arms that exist once the two-agent pipeline is built (D5).
PENDING_ARMS = ("agents", "agents_no_validator")


def build_agent_controller(
    name: str,
    *,
    simulation: Simulation,
    scenario: Scenario,
    client: LLMClient | None = None,
    logger: PromptLogger | None = None,
    run_id: str = "",
    **kwargs: Any,
) -> Controller:
    """One LLM-driven controller for one run.

    ``client`` and ``logger`` are injectable so that a test can script the model's
    answers and read back exactly what was sent. In a real run they are built from the
    environment, and the prompt log is named after the run.
    """
    llm = client or build_llm_client()
    prompt_log = logger or logger_for_run(run_id or f"{scenario.id}_{name}")

    if name == "single_agent":
        return SingleAgentController(
            client=llm,
            network=simulation.network,
            logger=prompt_log,
            **kwargs,
        )

    if name in PENDING_ARMS:
        raise NotImplementedError(
            f"the {name!r} arm is the monitor + planner pipeline, built on D5; "
            "single_agent is the end-to-end agent available on D4"
        )

    raise KeyError(f"{name!r} is not an LLM-driven controller")
