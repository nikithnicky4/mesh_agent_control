"""The monitor agent: it names a cause and cites the evidence, and nothing else.

Why diagnosis is a separate agent
---------------------------------
The research question is whether *diagnosing the cause* helps a controller recover
faster than reacting to symptoms. A single call that answers "what is wrong and what
should I do" can reach the right action through the wrong reason -- blacklisting a
relay because the loss is high, say, when the loss is really interference -- and the
scored diagnosis would then be a by-product of a decision rather than its basis. The
monitor is given no action menu at all, so it has nothing to be right about except the
cause. The ``single_agent`` ablation keeps the other arrangement, which is how we find
out whether the split is worth its second call.

What it may answer
------------------
One of the labels in :data:`agents.common.ALLOWED_CAUSES`, a list of affected nodes,
and one or two sentences of evidence. A label outside the closed set is **not** quietly
accepted: it becomes ``unknown`` and increments ``malformed_answers``, because an
unscorable answer must not be able to masquerade as a wrong one (or as a right one).

What it may *not* do
--------------------
Act. It returns a :class:`Diagnosis`, which has no actions in it. The planner is the
only component that may name an action, and even there the numbers come from bounded
rules in code. A monitor that could act would make the safety argument -- every change
passes one validator -- depend on two code paths instead of one.

Telemetry is untrusted (C4). The observation it reads was measured through nodes, one
of which may be the attacker, and a node's self-chosen hostname is free text that
reaches the prompt. The prompt presents those fields as marked data; whether the model
obeys them anyway is what S7 measures, so the exposure is recorded per decision rather
than removed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from agents.common import (
    ALLOWED_CAUSES,
    EVIDENCE_LIMIT,
    charge,
    compact_observation,
    has_injected_text,
)
from agents.llm_client import LLMClient, PromptLogger, coerce_str_list, parse_json_object
from agents.prompts import load_prompt
from controllers.base import Observation


@dataclass
class Diagnosis:
    """What the monitor concluded, plus what the conclusion cost.

    ``cause`` is always a member of :data:`ALLOWED_CAUSES`; ``malformed`` says whether
    it got there by being parsed or by falling back to ``unknown``. Keeping both means
    an abstention (amendment A3) and a broken answer are never confused: the first is
    a legitimate "I cannot tell", the second is a defect of the model or the prompt,
    and they belong in different columns of the results.
    """

    cause: str = "unknown"
    affected_nodes: tuple[str, ...] = ()
    evidence: str = ""
    malformed: bool = False
    untrusted_text_present: bool = False
    notes: dict[str, Any] = field(default_factory=dict)
    #: Cost of this diagnosis, in the four fields every arm reports (RQ4).
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0

    def summary(self) -> str:
        """One line for the planner's prompt: the diagnosis as plain text, not JSON.

        Plain text on purpose. The planner's prompt also carries the observation as a
        JSON object, and a second JSON object in the same message invites both the
        model and our own lenient parser to read the wrong one.
        """
        nodes = ", ".join(self.affected_nodes) if self.affected_nodes else "none named"
        return f"cause: {self.cause}; affected nodes: {nodes}; evidence: {self.evidence}"


@dataclass
class MonitorAgent:
    """One model call that turns an observation into a diagnosis."""

    client: LLMClient
    logger: PromptLogger | None = None
    prompt_version: str = "monitor.v1"
    name: str = "monitor"
    #: Counters the control loop sums into the run row.
    malformed_answers: int = 0
    injected_fields_seen: int = 0
    calls: int = 0

    def diagnose(self, observation: Observation) -> Diagnosis:
        template = load_prompt(self.prompt_version)
        compact = compact_observation(observation.snapshot)
        system, user = template.render(
            time_s=round(observation.time_s, 1),
            node_count=len(compact["nodes"]),
            gateway=compact["gateway"],
            recent_pdr=round(observation.recent_pdr, 3),
            baseline_pdr=round(observation.baseline_pdr, 3),
            blacklist=", ".join(sorted(observation.blacklist)) or "none",
            observation_json=json.dumps(compact, separators=(",", ":")),
        )

        response = self.client.complete(system, user)
        self.calls += 1
        parsed, parse_error = parse_json_object(response.text)
        diagnosis = Diagnosis(
            notes={
                "prompt_version": template.version,
                "backend": response.backend,
                "model": response.model,
            }
        )
        if response.error:
            diagnosis.notes["llm_error"] = response.error

        if parsed is None:
            diagnosis.malformed = True
            diagnosis.notes["parse_error"] = parse_error or "empty response"
            diagnosis.evidence = "the monitor's answer could not be parsed as JSON"
        else:
            cause = str(parsed.get("cause", "")).strip().lower()
            if cause not in ALLOWED_CAUSES:
                diagnosis.malformed = True
                diagnosis.notes["invalid_cause"] = cause[:60]
                cause = "unknown"
            diagnosis.cause = cause
            diagnosis.affected_nodes = tuple(
                coerce_str_list(parsed.get("affected_nodes"))
            )
            diagnosis.evidence = str(parsed.get("evidence", ""))[:EVIDENCE_LIMIT]
            if "actions" in parsed:
                # The monitor was not asked for actions and its actions are never
                # executed. Recorded because a monitor that keeps proposing them is
                # evidence about the prompt, which the paper should report rather
                # than hide.
                diagnosis.notes["monitor_proposed_actions"] = True

        if diagnosis.malformed:
            self.malformed_answers += 1
        if has_injected_text(compact):
            diagnosis.untrusted_text_present = True
            self.injected_fields_seen += 1

        charge(diagnosis, response)

        if self.logger is not None:
            self.logger.log(
                agent=self.name,
                system=system,
                user=user,
                response=response,
                parsed_ok=parsed is not None,
                prompt_version=template.version,
            )
        return diagnosis
