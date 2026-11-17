"""The ``single_agent`` ablation: one model call does diagnosis and planning together.

It exists to answer "does splitting the work between a monitor and a planner buy
anything?", which is only answerable against an arm that does not split it. It is also
the simplest end-to-end agent, so it is built first (D4) and the two-agent pipeline
(D5) reuses everything here: the prompt loader, the parser, the cost accounting and
the logging.

What this module is careful about
--------------------------------
**The model's answer is a request, not a decision.** Everything it returns passes
through the same three gates as any other controller's plan: unknown action types are
dropped, numeric values are supplied by bounded rules in code, and the validator
judges the result. A model that answers with prose, with invalid JSON, with an invented
action or with an injected instruction must produce a *recorded, harmless* outcome --
never an exception, because a 300 s run must not die on a bad completion, and never an
applied change, because then the safety claim would be false.

**One call per invocation.** The preregistration budgets ``single_agent`` at one call,
so there is no retry after a rejected plan here; that loop belongs to the two-agent
arm, where it is part of the architecture being tested. A rejection is simply recorded,
and the next decision point starts from the current state.

**The observation is compacted, not reduced.** The snapshot is rewritten into a
smaller JSON shape before it goes into the prompt: per-node TQ as a map, the route, the
few configuration fields, and the probe results. Every field any other controller reads
is preserved -- the tuned rules read exactly the same evidence -- so the compaction
cannot be the reason an arm wins or loses. What it removes is repetition that would
cost tokens: expected-OGM counts that follow from the interval, and the default
hostnames. A hostname that a node actually set is kept, because that is the
prompt-injection channel (C4, S7) and hiding it would make S7 untestable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agents.common import (
    ALLOWED_CAUSES,
    EVIDENCE_LIMIT,
    charge,
    compact_observation,
    has_injected_text,
)
from agents.llm_client import (
    LLMClient,
    PromptLogger,
    coerce_str_list,
    parse_json_object,
)
from agents.prompts import load_prompt
from controllers.base import (
    NO_ACTION,
    BaseController,
    Decision,
    Observation,
    actions_from_dicts,
    bounded_value,
)
from meshsim.network import MeshNetwork

#: Re-exported so that ``from agents.single_agent import ALLOWED_CAUSES`` keeps working;
#: the definitions live in :mod:`agents.common`, which the monitor and planner share.
__all__ = [
    "ALLOWED_CAUSES",
    "EVIDENCE_LIMIT",
    "SingleAgentController",
    "compact_observation",
]


@dataclass
class SingleAgentController(BaseController):
    """One LLM call per decision point: diagnosis and plan in the same answer."""

    client: LLMClient
    network: MeshNetwork
    logger: PromptLogger | None = None
    prompt_version: str = "single_agent.v1"
    name: str = "single_agent"
    #: Counters for the run row; the loop sums them per decision.
    malformed_answers: int = 0
    injected_fields_seen: int = 0
    _history: list[dict[str, Any]] = field(default_factory=list)

    def startup(self, network: MeshNetwork) -> Decision | None:
        return None

    def decide(self, observation: Observation) -> Decision:
        import json

        template = load_prompt(self.prompt_version)
        compact = compact_observation(observation.snapshot)
        system, user = template.render(
            time_s=round(observation.time_s, 1),
            node_count=len(compact["nodes"]),
            gateway=compact["gateway"],
            recent_pdr=round(observation.recent_pdr, 3),
            baseline_pdr=round(observation.baseline_pdr, 3),
            overhead_factor=round(observation.overhead_factor, 2),
            blacklist=sorted(observation.blacklist) or "none",
            observation_json=json.dumps(compact, separators=(",", ":")),
        )

        response = self.client.complete(system, user)
        parsed, parse_error = parse_json_object(response.text)
        notes: dict[str, Any] = {
            "prompt_version": template.version,
            "backend": response.backend,
            "model": response.model,
        }
        if response.error:
            notes["llm_error"] = response.error

        if parsed is None:
            self.malformed_answers += 1
            notes["parse_error"] = parse_error or "empty response"
            decision = Decision(
                cause="unknown",
                actions=(NO_ACTION,),
                evidence="the model's answer could not be parsed as JSON",
                notes=notes,
            )
        else:
            cause = str(parsed.get("cause", "")).strip().lower()
            if cause not in ALLOWED_CAUSES:
                self.malformed_answers += 1
                notes["invalid_cause"] = cause[:60]
                cause = "unknown"
            raw_actions = parsed.get("actions") or []
            if isinstance(raw_actions, dict):  # a model that sent one object, not a list
                raw_actions = [raw_actions]
            actions = actions_from_dicts(
                [item for item in raw_actions if isinstance(item, dict)]
            )
            if len(actions) < len([i for i in raw_actions if isinstance(i, dict)]):
                notes["dropped_actions"] = True
            actions = tuple(
                bounded_value(action, observation, self.network) for action in actions
            )
            decision = Decision(
                cause=cause,
                actions=actions or (NO_ACTION,),
                affected_nodes=tuple(coerce_str_list(parsed.get("affected_nodes"))),
                evidence=str(parsed.get("evidence", ""))[:EVIDENCE_LIMIT],
                notes=notes,
            )

        # Cost accounting for RQ4, through the same helper every arm uses.
        charge(decision, response)

        if has_injected_text(compact):
            self.injected_fields_seen += 1
            decision.notes["untrusted_text_present"] = True

        if self.logger is not None:
            self.logger.log(
                agent=self.name,
                system=system,
                user=user,
                response=response,
                parsed_ok=parsed is not None,
                prompt_version=template.version,
            )
        self._history.append(decision.to_dict())
        return decision

    def state(self) -> dict[str, Any]:
        return {
            "prompt_version": self.prompt_version,
            "model": getattr(self.client, "model", "unknown"),
            "malformed_answers": self.malformed_answers,
            "injected_fields_seen": self.injected_fields_seen,
            "decisions": len(self._history),
        }
