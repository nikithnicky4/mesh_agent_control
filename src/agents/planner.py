"""The planner agent: given a diagnosis, it chooses the *type* of change to make.

Why it never chooses a number
-----------------------------
LLMNet (DCOSS 2026) found plain LLMs weak at numeric tuning of mesh parameters, and we
take that finding seriously rather than re-discovering it: the prompt asks for an action
*kind* and a target only, and :func:`controllers.base.bounded_value` -- ordinary Python,
with the same bounds for every arm -- supplies the value.

A model that sends a ``value`` anyway keeps it, and is **not** silently clamped. That is
deliberate, for two reasons. It is what the tuned rule baseline does (it computes its
own numbers), so the arms stay comparable; and an out-of-bounds request then reaches the
validator, where it becomes a *recorded* rejection instead of a quiet correction. A
clamp would make the agent look better than it was by hiding the bad answer -- the
60-second OGM interval would appear in the log as a sensible 0.5 s.

The retry, and why both agent arms have it
------------------------------------------
A rejected plan goes back to the planner together with the validator's reason, once
(amendment A4): a second planner call inside the same invocation, billed to the same
decision, capped at one. That loop is part of the architecture under test -- it is the
arrow from the validator back to the planner in Fig. 1 -- so it must run identically in
``agents`` and ``agents_no_validator``. The ablation's validator is in shadow mode: it
still evaluates, still reports its reason, and the planner still revises. The *only*
difference between the two arms is whether a plan that is still unsafe after the retry
is applied to the mesh. If only the enforcing arm revised its plans, H4 would compare
two different agents rather than one agent with and without a safety layer.

What a bad answer does
----------------------
Nothing, loudly. Prose, invalid JSON, an invented action kind, an injected instruction:
each produces a recorded ``no_action`` and a counter, never an exception (a 300 s run
must not die on one bad completion) and never an applied change (or the safety claim
would be false).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from agents.common import EVIDENCE_LIMIT, charge
from agents.llm_client import LLMClient, PromptLogger, parse_json_object
from agents.monitor import Diagnosis
from agents.prompts import load_prompt
from controllers.base import (
    NO_ACTION,
    Action,
    Observation,
    actions_from_dicts,
    bounded_value,
)
from meshsim.network import MeshNetwork

#: What the planner is told when it is asked for the first plan of an invocation.
NO_REJECTION = "This is your first plan for this observation."

#: How many times one invocation may re-ask the planner after a rejection (A4).
MAX_PLANNER_RETRIES = 1


@dataclass
class Plan:
    """The actions the planner asked for, plus what asking cost."""

    actions: tuple[Action, ...] = (NO_ACTION,)
    rationale: str = ""
    malformed: bool = False
    retries: int = 0
    notes: dict[str, Any] = field(default_factory=dict)
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0


@dataclass
class PlannerAgent:
    """One model call that turns a diagnosis into a plan of at most two actions."""

    client: LLMClient
    network: MeshNetwork
    logger: PromptLogger | None = None
    prompt_version: str = "planner.v1"
    name: str = "planner"
    #: Counters the control loop sums into the run row.
    malformed_answers: int = 0
    dropped_actions: int = 0
    calls: int = 0

    def plan(
        self,
        observation: Observation,
        diagnosis: Diagnosis,
        *,
        rejection: str = "",
        plan: Plan | None = None,
    ) -> Plan:
        """Ask for a plan, or -- with ``rejection`` set -- for a revision of one.

        ``plan`` lets a retry accumulate its cost onto the same :class:`Plan` object,
        so one invocation reports one bill however many calls went into it (A4).
        """
        template = load_prompt(self.prompt_version)
        compact = _observation_json(observation)
        system, user = template.render(
            time_s=round(observation.time_s, 1),
            node_count=len(compact["nodes"]),
            gateway=compact["gateway"],
            recent_pdr=round(observation.recent_pdr, 3),
            baseline_pdr=round(observation.baseline_pdr, 3),
            overhead_factor=round(observation.overhead_factor, 2),
            blacklist=", ".join(sorted(observation.blacklist)) or "none",
            observation_json=json.dumps(compact, separators=(",", ":")),
            diagnosis=diagnosis.summary(),
            rejection=rejection or NO_REJECTION,
        )

        response = self.client.complete(system, user)
        self.calls += 1
        result = plan or Plan()
        if rejection:
            result.retries += 1
        parsed, parse_error = parse_json_object(response.text)
        result.notes.update(
            {
                "prompt_version": template.version,
                "backend": response.backend,
                "model": response.model,
            }
        )
        if response.error:
            result.notes["llm_error"] = response.error

        if parsed is None:
            result.malformed = True
            self.malformed_answers += 1
            result.notes["parse_error"] = parse_error or "empty response"
            result.actions = (NO_ACTION,)
            result.rationale = "the planner's answer could not be parsed as JSON"
        else:
            raw = parsed.get("actions") or []
            if isinstance(raw, dict):  # a model that sent one object, not a list
                raw = [raw]
            proposed = [item for item in raw if isinstance(item, dict)]
            actions = actions_from_dicts(proposed)
            if len(actions) < len(proposed):
                # An action kind outside the menu. Dropped rather than guessed at,
                # and counted: how often a model invents an action is a result.
                result.notes["dropped_actions"] = True
                self.dropped_actions += len(proposed) - len(actions)
            actions = tuple(
                bounded_value(action, observation, self.network) for action in actions
            )
            result.actions = actions or (NO_ACTION,)
            result.rationale = str(parsed.get("rationale", ""))[:EVIDENCE_LIMIT]

        charge(result, response)

        if self.logger is not None:
            self.logger.log(
                agent=self.name if not rejection else f"{self.name}_retry",
                system=system,
                user=user,
                response=response,
                parsed_ok=parsed is not None,
                prompt_version=template.version,
            )
        return result


def _observation_json(observation: Observation) -> dict[str, Any]:
    """The same compaction the monitor and the single agent see (agents.common)."""
    from agents.common import compact_observation

    return compact_observation(observation.snapshot)
