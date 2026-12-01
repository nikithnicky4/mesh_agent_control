"""Builds the LLM-driven arms of the study, so the runner needs no LLM knowledge.

``controllers/registry.py`` calls :func:`build_agent_controller` lazily, which keeps
the three offline arms runnable on a machine with no model, no key and no network --
and keeps the import of ``openai`` out of the baselines entirely.

The three LLM-driven arms:

``single_agent``         one call does diagnosis and planning (:mod:`agents.single_agent`).
``agents``               monitor -> planner -> enforcing validator, with a rejected
                         plan returned to the planner with its reason
                         (:mod:`agents.pipeline`).
``agents_no_validator``  the same pipeline with the validator in shadow mode. The
                         difference between the two arms is *only* the ``enforce``
                         flag of the validator the control loop builds (see the
                         registry), so H4 compares two arms that share every line of
                         their decision code -- the same class, the same prompts, the
                         same retry. Anything else would confound the ablation.

A model is chosen only by environment variable (``LLM_BACKEND``, ``LLM_BASE_URL``,
``LLM_MODEL``), and the default is the offline mock, so no run can become a paid one
because a variable was forgotten.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agents.local_controller import LocalAgentController
from agents.llm_client import (
    LLM_LOG_DIR,
    LLMClient,
    PromptLogger,
    build_llm_client,
    logger_for_run,
)
from agents.monitor import MonitorAgent
from agents.pipeline import AgentPipelineController
from agents.planner import PlannerAgent
from agents.single_agent import SingleAgentController
from agents.validator import Validator
from controllers.base import Controller
from meshsim.scenarios import Scenario
from meshsim.simulation import Simulation

#: The arms that run the two-agent pipeline. They are listed rather than hard-coded
#: into an ``if`` so that the one difference between them stays visible: both build
#: the same class, and the registry decides whether its validator may block.
PIPELINE_ARMS = ("agents", "agents_no_validator")


def build_agent_controller(
    name: str,
    *,
    simulation: Simulation,
    scenario: Scenario,
    client: LLMClient | None = None,
    logger: PromptLogger | None = None,
    validator: Validator | None = None,
    run_id: str = "",
    llm_log_dir: Path | None = None,
    **kwargs: Any,
) -> Controller:
    """One LLM-driven controller for one run.

    ``client`` and ``logger`` are injectable so that a test can script the model's
    answers and read back exactly what was sent. In a real run they are built from the
    environment, and the prompt log is named after the run.

    ``validator`` must be the instance the control loop will use (the runner passes it
    in). Only the pipeline arms need it, and only to tell the planner why a plan was
    rejected; the verdict that counts is still the loop's.

    ``llm_log_dir`` scopes the prompt log to one batch. The logger *appends*, and a
    run id is not unique across batches, so without this a real run would write into
    the file a mock run of the same cell wrote on another day -- and the record of
    "every prompt and response" would be two experiments mixed in one file.
    """
    llm = client or build_llm_client()
    prompt_log = logger or logger_for_run(
        run_id or f"{scenario.id}_{name}", directory=llm_log_dir or LLM_LOG_DIR
    )

    if name == "agents_local":
        # The decentralised arm shares the simulation's per-node blacklist dict, so a
        # node sees what it has already refused and the routing layer honours it.
        return LocalAgentController(
            client=llm,
            network=simulation.network,
            logger=prompt_log,
            local_blacklist=simulation.local_blacklist,
            **kwargs,
        )

    if name == "single_agent":
        return SingleAgentController(
            client=llm,
            network=simulation.network,
            logger=prompt_log,
            **kwargs,
        )

    if name in PIPELINE_ARMS:
        from controllers.registry import spec

        return AgentPipelineController(
            monitor=MonitorAgent(client=llm, logger=prompt_log),
            planner=PlannerAgent(
                client=llm, network=simulation.network, logger=prompt_log
            ),
            # Falling back to a fresh validator keeps the class usable from a test or
            # a notebook; its ``enforce`` still comes from the arm's definition, never
            # from a default, so no run can be produced with the wrong safety setting.
            validator=validator
            or Validator(enforce=spec(name).enforces_validator),
            simulation=simulation,
            name=name,
            **kwargs,
        )

    raise KeyError(f"{name!r} is not an LLM-driven controller")
