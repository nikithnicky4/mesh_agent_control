"""The decentralised arm: one small agent per node, no coordinator (amendment A11).

One LLM call per **woken** node per round, producing that node's cause and its one
action together. There is no monitor/planner split: the centralised design splits them
because reasoning over sixteen nodes is hard, and locally it is not -- a node has one
next hop and does not have to choose among sixteen suspects (plan sections 2 and 4.1).

**Where the "no coordinator" claim is enforced, rather than asserted**

* each node is handed only :func:`agents.local_observation.build_local_view`, which
  carries nothing it could not have collected itself;
* each node wakes on its **own** failing probes and nobody else's
  (:func:`agents.local_observation.wake_set`);
* each node's action is judged by :func:`agents.local_validator.validate_local_action`
  against that node's own view, and may only target that node or its one-hop
  neighbours;
* a ``blacklist_neighbor`` carries ``owner`` and is therefore **local**: it leaves the
  target in every other node's routing table.

This class is still, mechanically, one object inside one process -- the simulator runs
sixteen agents the way it runs sixteen radios. What makes the result about
decentralisation is that no step above may read anything outside one node's view, and
the tests assert exactly that.

**Cost.** Calls per round equal the number of woken nodes. The loop's invocation
budget (``DECISION_BUDGET``, amendment A2) is unchanged and shared with every other
arm, so the decentralised arm gets the same number of decision *points* as the
baselines -- it simply spends more calls inside each one, which is what H5d measures.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from agents.common import charge
from agents.llm_client import LLMClient, parse_json_object
from agents.local_observation import build_local_view, wake_set
from agents.local_validator import LocalVerdict, validate_local_action
from agents.prompts import load_prompt
from controllers.base import (
    NO_ACTION,
    Action,
    ActionKind,
    BaseController,
    Decision,
    Observation,
    bounded_value,
)
from meshsim.network import MeshNetwork

#: The causes a local agent may name. Deliberately *not* the centralised set: a node
#: judges its own situation, so ``healthy`` replaces ``none`` and the compound
#: ``interference+grayhole`` is absent -- one node sees one next hop, and the compound
#: label is a statement about the mesh, which no node is in a position to make.
LOCAL_CAUSES: frozenset[str] = frozenset(
    {"blackhole", "grayhole", "interference", "failure", "mobility", "healthy"}
)

REASON_LIMIT = 300


@dataclass
class LocalAgentController(BaseController):
    """``agents_local``: one agent per node, decided locally, validated locally."""

    client: LLMClient
    network: MeshNetwork
    logger: Any = None
    prompt_version: str = "local_agent.v1"
    name: str = "agents_local"
    #: Shared with the simulation, so a node sees what it has already refused.
    local_blacklist: dict[str, set[str]] = field(default_factory=dict)
    malformed_answers: int = 0
    rejected_actions: int = 0
    nodes_woken_total: int = 0
    rounds: int = 0
    _rejections: dict[str, int] = field(default_factory=dict)
    _history: list[dict[str, Any]] = field(default_factory=list)

    def startup(self, network: MeshNetwork) -> Decision | None:
        return None

    # --- one node's turn ----------------------------------------------------

    def _ask_one_node(
        self, me: str, view: dict[str, Any], observation: Observation
    ) -> tuple[str, Action, dict[str, Any], Any]:
        """One call, one answer, one validated action for node ``me``.

        Returns the raw response as well, so the caller can charge its cost to the
        round's decision: every woken node's call is part of the same decision point
        (the same accounting amendment A4 fixed for the planner's retry).
        """
        template = load_prompt(self.prompt_version)
        system, user = template.render(
            me=me,
            time_s=view.get("time_s"),
            view=json.dumps(view, separators=(",", ":")),
        )
        response = self.client.complete(system, user)
        parsed, parse_error = parse_json_object(response.text)
        # `cause` is written below once it is validated; the loop's oracle scorer
        # reads it per node (A11.3), so it must be in the note and not only in the
        # aggregated run-level cause.
        note: dict[str, Any] = {"node": me, "model": response.model}

        if parsed is None:
            self.malformed_answers += 1
            note["parse_error"] = parse_error or "empty response"
            note["cause"] = "unknown"
            self._log(me, system, user, response, False, template.version)
            return "unknown", NO_ACTION, note, response

        cause = str(parsed.get("cause", "")).strip().lower()
        if cause not in LOCAL_CAUSES:
            self.malformed_answers += 1
            note["invalid_cause"] = cause[:60]
            cause = "unknown"
        note["cause"] = cause

        raw = parsed.get("action")
        if isinstance(raw, list):  # a model that sent a list of one
            raw = raw[0] if raw else None
        if not isinstance(raw, dict):
            self.malformed_answers += 1
            note["no_action_object"] = True
            self._log(me, system, user, response, True, template.version)
            return cause, NO_ACTION, note, response

        try:
            kind = ActionKind(str(raw.get("kind", "")).strip())
        except ValueError:
            self.malformed_answers += 1
            note["invalid_kind"] = str(raw.get("kind", ""))[:40]
            self._log(me, system, user, response, True, template.version)
            return cause, NO_ACTION, note, response

        action = Action(
            kind=kind,
            target=str(raw.get("target", me)).strip() or me,
            value=None,  # bounded rules pick every number (D3)
            reason=str(raw.get("reason", ""))[:REASON_LIMIT],
            owner=me,
        )

        verdict: LocalVerdict = validate_local_action(action, view)
        if not verdict:
            self.rejected_actions += 1
            self._rejections[verdict.check] = self._rejections.get(verdict.check, 0) + 1
            note["rejected"] = verdict.reason
            note["rejected_check"] = verdict.check
            self._log(me, system, user, response, True, template.version)
            return cause, NO_ACTION, note, response

        if not action.is_no_action:
            action = bounded_value(action, observation, self.network)
            # bounded_value rebuilds the action, so re-attach the owner.
            action = Action(
                action.kind, action.target, action.value, action.reason, owner=me
            )
        note["action"] = str(action)
        self._log(me, system, user, response, True, template.version)
        return cause, action, note, response

    def _log(self, me, system, user, response, parsed_ok, version) -> None:
        if self.logger is None:
            return
        self.logger.log(
            agent=f"local:{me}",
            system=system,
            user=user,
            response=response,
            parsed_ok=parsed_ok,
            prompt_version=version,
        )

    # --- the round ----------------------------------------------------------

    def decide(self, observation: Observation) -> Decision:
        self.rounds += 1
        woken = wake_set(observation.snapshot, local_blacklists=self.local_blacklist)
        self.nodes_woken_total += len(woken)

        notes: dict[str, Any] = {
            "prompt_version": self.prompt_version,
            "woken": list(woken),
            "nodes_woken": len(woken),
        }
        if not woken:
            # Nobody's own traffic is failing, so nobody spends a call. This is the
            # whole reason the decentralised arm is affordable (plan section 4.1).
            notes["no_node_woken"] = True
            decision = Decision(cause="healthy", actions=(NO_ACTION,), notes=notes)
            self._history.append(decision.to_dict())
            return decision

        actions: list[Action] = []
        causes: list[str] = []
        per_node: list[dict[str, Any]] = []
        responses: list[Any] = []
        for me in woken:
            view = build_local_view(
                observation.snapshot, me, local_blacklist=self.local_blacklist.get(me, ())
            )
            cause, action, note, response = self._ask_one_node(me, view, observation)
            causes.append(cause)
            per_node.append(note)
            responses.append(response)
            if not action.is_no_action:
                actions.append(action)

        notes["per_node"] = per_node
        notes["rejected_by_check"] = dict(self._rejections)

        # The run-level cause is the one the woken nodes most often named. It exists
        # only so the shared run row has a `cause` column to score; no node ever sees
        # it, and nothing in the decentralised design depends on agreement.
        ranked = sorted(
            {c for c in causes if c != "unknown"},
            key=lambda c: (-causes.count(c), c),
        )
        decision = Decision(
            cause=ranked[0] if ranked else "unknown",
            actions=tuple(actions) or (NO_ACTION,),
            affected_nodes=tuple(
                sorted({a.target for a in actions if a.kind is ActionKind.BLACKLIST_NEIGHBOR})
            ),
            evidence=f"{len(woken)} node(s) saw their own traffic failing",
            notes=notes,
        )
        # One call per woken node, all billed to this one decision point.
        for response in responses:
            charge(decision, response)
        self._history.append(decision.to_dict())
        return decision

    def state(self) -> dict[str, Any]:
        return {
            "prompt_version": self.prompt_version,
            "model": getattr(self.client, "model", "unknown"),
            "malformed_answers": self.malformed_answers,
            "rejected_actions": self.rejected_actions,
            "rejected_by_check": dict(self._rejections),
            "rounds": self.rounds,
            "nodes_woken_total": self.nodes_woken_total,
            "mean_nodes_woken": (
                round(self.nodes_woken_total / self.rounds, 2) if self.rounds else 0.0
            ),
            "decisions": len(self._history),
        }
