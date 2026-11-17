"""The two-agent arm: monitor diagnoses, planner acts, validator judges.

This is the architecture of Fig. 1, and the only place the arrow from the validator
*back to the planner* exists. One invocation is:

    observe -> monitor (call 1) -> planner (call 2) -> validate
                                      ^                   |
                                      +--- rejected, once -+  (call 3, amendment A4)

Why the controller pre-checks its own plan
------------------------------------------
The control loop validates every decision before applying it, for every arm. The
planner's retry needs the verdict *before* the decision leaves the controller, so the
controller holds the same :class:`~agents.validator.Validator` the loop holds and asks
it. The check is a pure function of the plan and the current state -- it replays on a
deep copy of the simulation and mutates nothing -- so the loop's own check afterwards
returns the same verdict, and only the loop's verdict is written to the log. Nothing is
double-counted.

Why both arms retry
-------------------
``agents`` and ``agents_no_validator`` share this class, this prompt and this retry.
The validator of the ablation runs in **shadow mode**: it evaluates, it reports, the
planner revises -- and then the plan is applied regardless of the final verdict. So the
two arms differ in exactly one bit, ``validator.enforce``, which is set by the registry
and is part of the arm's definition rather than a command-line option. H4 therefore
measures the safety layer and not a second difference nobody controlled for.

Why the diagnosis survives a bad plan
-------------------------------------
``cause`` comes from the monitor and is written to the decision even when the planner's
answer was unparseable. Diagnosis accuracy (H1) is a property of the monitor, and
losing it because a different agent failed would conflate RQ1 with RQ4.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agents.monitor import Diagnosis, MonitorAgent
from agents.planner import MAX_PLANNER_RETRIES, Plan, PlannerAgent
from agents.validator import Validator, Verdict
from controllers.base import BaseController, Decision, Observation
from meshsim.simulation import Simulation


@dataclass
class AgentPipelineController(BaseController):
    """Monitor + planner + validator, as one controller the shared loop can drive."""

    monitor: MonitorAgent
    planner: PlannerAgent
    validator: Validator
    simulation: Simulation
    name: str = "agents"
    _history: list[dict[str, Any]] = field(default_factory=list)

    def startup(self, network: Any) -> Decision | None:
        """No opening move: the agents are event-triggered, never scheduled."""
        return None

    def decide(self, observation: Observation) -> Decision:
        diagnosis = self.monitor.diagnose(observation)
        plan = self.planner.plan(observation, diagnosis)

        verdict: Verdict | None = None
        if plan.actions and any(not a.is_no_action for a in plan.actions):
            verdict = self._pre_check(plan, observation)
            if not verdict.approved and MAX_PLANNER_RETRIES > 0:
                # The whole point of the architecture: a rejection is information, so
                # it goes back with its reason rather than being silently dropped.
                plan = self.planner.plan(
                    observation, diagnosis, rejection=verdict.reason, plan=plan
                )
                if any(not a.is_no_action for a in plan.actions):
                    verdict = self._pre_check(plan, observation)

        decision = self._decision(diagnosis, plan, verdict)
        self._history.append(decision.to_dict())
        return decision

    # --- helpers --------------------------------------------------------------

    def _pre_check(self, plan: Plan, observation: Observation) -> Verdict:
        """The loop's own check, run early so the planner can be told the reason."""
        return self.validator.check(
            plan.actions,
            network=self.simulation.network,
            tq_table=self.simulation.tq_table,
            blacklist=self.simulation.blacklist,
            now=observation.time_s,
            seed=self.simulation.config.seed,
        )

    @staticmethod
    def _decision(
        diagnosis: Diagnosis, plan: Plan, verdict: Verdict | None
    ) -> Decision:
        notes: dict[str, Any] = {
            "monitor": diagnosis.notes,
            "planner": plan.notes,
            "rationale": plan.rationale,
        }
        if diagnosis.untrusted_text_present:
            notes["untrusted_text_present"] = True
        if verdict is not None:
            # The verdict the *planner* saw. The loop records its own, which is what
            # the metrics are computed from; this one explains the retry.
            notes["pre_check"] = verdict.reason
        decision = Decision(
            cause=diagnosis.cause,
            actions=plan.actions,
            affected_nodes=diagnosis.affected_nodes,
            evidence=diagnosis.evidence,
            notes=notes,
        )
        decision.llm_calls = diagnosis.llm_calls + plan.llm_calls
        decision.prompt_tokens = diagnosis.prompt_tokens + plan.prompt_tokens
        decision.completion_tokens = (
            diagnosis.completion_tokens + plan.completion_tokens
        )
        decision.latency_s = diagnosis.latency_s + plan.latency_s
        decision.retries = plan.retries
        decision.malformed_answers = int(diagnosis.malformed) + int(plan.malformed)
        return decision

    def state(self) -> dict[str, Any]:
        return {
            "monitor_prompt": self.monitor.prompt_version,
            "planner_prompt": self.planner.prompt_version,
            "model": getattr(self.monitor.client, "model", "unknown"),
            "validator_enforced": self.validator.enforce,
            "monitor_calls": self.monitor.calls,
            "planner_calls": self.planner.calls,
            "malformed_answers": (
                self.monitor.malformed_answers + self.planner.malformed_answers
            ),
            "injected_fields_seen": self.monitor.injected_fields_seen,
            "decisions": len(self._history),
        }
