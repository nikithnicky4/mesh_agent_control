"""What every controller is, what it may see, and what it may do.

One interface for all six controllers of the study (``fixed``, ``rules``,
``best_static``, ``agents``, ``agents_no_validator``, ``single_agent``), because the
comparison is only meaningful if the arms differ in *one* respect: how they decide.
Everything else -- the observation they are given, the action menu they may choose
from, how a value is turned into a configuration change, and when they are asked --
is defined here and shared.

The action menu is fixed (project plan box 3) and deliberately small:

``set_ogm_interval``   trade detection speed against control overhead
``set_tx_power``       trade range against nothing useful in this topology (see below)
``set_channel``        escape interference -- safe mesh-wide, harmful for one node
``blacklist_neighbor`` stop routing through a node: the only action against an attacker
``no_action``          the choice that must stay available, or a controller cannot
                       react to "nothing is wrong" except by breaking something

**The LLM picks the action type; bounded rules pick the number** (assumption D3).
Related work (LLMNet) found language models weak at numeric tuning, and an auditable
experiment needs every applied value to come from code that can be read. So a planner
returns ``set_ogm_interval`` and :func:`bounded_value` decides *0.5 s*, within the
bounds of the parameter table. What the planner does choose freely is the **target** --
and that is where an unsafe plan comes from: moving one node to another channel
isolates it, blacklisting an honest relay cuts off everything behind it. Those are the
plans the validator must catch (H4).

A note on ``set_tx_power``: in the 4x4 grid at 80 m spacing, 20 dBm gives exactly
100 m of range, and any reduction drops below the 80 m spacing and breaks every link.
So no *beneficial* transmit-power change exists in this topology; the bounded rule
therefore only ever raises power towards the maximum, and a reduction can only arrive
as an unsafe plan for the validator to reject. This is a property of the topology, not
of the method, and it is recorded as a limitation rather than hidden by removing the
action from the menu.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from meshsim.network import (
    ALLOWED_CHANNELS,
    OGM_INTERVAL_MAX_S,
    OGM_INTERVAL_MIN_S,
    TX_POWER_MAX_DBM,
    TX_POWER_MIN_DBM,
    MeshNetwork,
)

#: A target meaning "every live node", for mesh-wide changes. One *plan item*, so a
#: mesh-wide channel change costs one of the ``MAX_CHANGES_PER_ROUND`` slots rather
#: than sixteen. The validator judges the result, not the number of radios touched.
ALL_NODES = "*"


class ActionKind(str, Enum):
    """The fixed action menu. A planner that names anything else is rejected."""

    SET_OGM_INTERVAL = "set_ogm_interval"
    SET_TX_POWER = "set_tx_power"
    SET_CHANNEL = "set_channel"
    BLACKLIST_NEIGHBOR = "blacklist_neighbor"
    NO_ACTION = "no_action"


@dataclass(frozen=True)
class Action:
    """One configuration change: what to do, to whom, with which value, and why.

    ``reason`` is free text for the audit log only. Nothing reads it, and nothing may:
    a controller could otherwise smuggle state through it.
    """

    kind: ActionKind
    target: str = ALL_NODES
    value: float | int | None = None
    reason: str = ""
    #: The node that decided this action, for the decentralised arm (amendment A11).
    #: ``None`` means the action was decided centrally and has mesh-wide effect, which
    #: is every centralised arm and therefore the default. When set, a
    #: ``blacklist_neighbor`` is **local**: it removes ``target`` from ``owner``'s
    #: routing table only, and from nobody else's. Nothing else about an action
    #: depends on it.
    owner: str | None = None

    @property
    def is_no_action(self) -> bool:
        return self.kind is ActionKind.NO_ACTION

    def targets(self, network: MeshNetwork) -> list[str]:
        """The concrete nodes this action touches."""
        if self.is_no_action:
            return []
        if self.target == ALL_NODES:
            return network.up_node_ids()
        return [self.target]

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "kind": self.kind.value,
            "target": self.target,
            "value": self.value,
            "reason": self.reason,
        }
        # Only present when set, so the logs of the centralised arms are unchanged
        # byte for byte and every committed run still reproduces.
        if self.owner is not None:
            payload["owner"] = self.owner
        return payload

    def __str__(self) -> str:
        if self.is_no_action:
            return "no_action"
        value = "" if self.value is None else f"={self.value:g}" if isinstance(
            self.value, float
        ) else f"={self.value}"
        return f"{self.kind.value}({self.target}){value}"


NO_ACTION = Action(ActionKind.NO_ACTION, reason="nothing to do")


@dataclass(frozen=True)
class Observation:
    """Everything a controller is given at one decision point.

    Built by the control loop from the telemetry tools plus two numbers the gateway
    can count for itself (recent and baseline delivery). A controller never receives
    the :class:`~meshsim.metrics.MetricsCollector`, because that object knows *why*
    each packet died -- which is ground truth.
    """

    time_s: float
    #: The telemetry snapshot (``agents.tools.MeshTelemetry.snapshot``).
    snapshot: dict[str, Any]
    #: Delivery ratio of the most recent buckets, as counted at the gateway.
    recent_pdr: float
    #: Delivery ratio before anything looked wrong -- the reference for "degraded".
    baseline_pdr: float
    #: True when the cheap non-LLM anomaly check fired (D2).
    anomaly: bool
    #: Control traffic as a multiple of the all-defaults rate.
    overhead_factor: float
    #: Nodes already blacklisted, so a controller does not blacklist twice.
    blacklist: frozenset[str] = frozenset()
    #: Agent invocations still inside the budget (``AGENT_INVOCATION_BUDGET``).
    invocations_left: int = 0

    def nodes(self) -> list[dict[str, Any]]:
        return list(self.snapshot.get("nodes", []))

    def probes(self) -> list[dict[str, Any]]:
        return list(self.snapshot.get("probes", []))

    def nodes_without_route(self) -> list[str]:
        return list(self.snapshot.get("nodes_without_route", []))


@dataclass
class Decision:
    """What a controller concluded and wants done, plus what it cost to produce.

    ``cause`` is part of the interface and not only of the agents, because H1 compares
    diagnosis accuracy between ``agents`` and ``rules``: a baseline that acts without
    naming a cause could not be scored at all. The strings must be the frozen labels
    from ``meshsim.scenarios`` (``failure``, ``interference``, ``mobility``,
    ``blackhole``, ``grayhole``, ``interference+grayhole``, ``none``) or ``unknown``.
    """

    cause: str = "none"
    actions: tuple[Action, ...] = ()
    affected_nodes: tuple[str, ...] = ()
    evidence: str = ""
    #: Cost of this decision (RQ4). Zero for the non-LLM controllers.
    llm_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    #: Planner re-asks inside this one decision, after the validator rejected a plan
    #: (amendment A4; at most one). Reported per run so RQ4 can say how often the
    #: planner *needed* a retry rather than how often it was allowed one.
    retries: int = 0
    #: Answers that could not be parsed, or that named a cause or an action outside
    #: the closed sets. Counted per decision so a run row can separate "the model was
    #: wrong" from "the model was unreadable" (threat L3).
    malformed_answers: int = 0
    #: Anything the controller wants in the log but nothing may read back.
    notes: dict[str, Any] = field(default_factory=dict)

    @property
    def real_actions(self) -> tuple[Action, ...]:
        """The actions that would change something."""
        return tuple(action for action in self.actions if not action.is_no_action)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cause": self.cause,
            "actions": [action.to_dict() for action in self.actions],
            "affected_nodes": list(self.affected_nodes),
            "evidence": self.evidence,
            "llm_calls": self.llm_calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "latency_s": round(self.latency_s, 4),
            "retries": self.retries,
            "malformed_answers": self.malformed_answers,
            "notes": dict(self.notes),
        }


NO_DECISION = Decision(cause="none", actions=(NO_ACTION,))


class Controller(Protocol):
    """The one thing that differs between the arms of the study."""

    name: str

    def startup(self, network: MeshNetwork) -> Decision | None:
        """Optional one-off plan applied at t = 0, before any traffic.

        Only ``best_static`` uses it: its whole method is to choose a configuration in
        advance and never touch it again.
        """

    def decide(self, observation: Observation) -> Decision:
        """React to one observation."""


class BaseController:
    """Shared default behaviour: a name, no startup plan, and no action."""

    name = "base"

    def startup(self, network: MeshNetwork) -> Decision | None:  # noqa: D102
        return None

    def decide(self, observation: Observation) -> Decision:  # noqa: D102
        return Decision(cause="none", actions=(NO_ACTION,))


# --- bounded rules: the planner names the type, this file picks the number -------


def bounded_value(
    action: Action, observation: Observation, network: MeshNetwork
) -> Action:
    """Fill in a concrete, in-bounds value for an action that has none (D3).

    An action that already carries a value keeps it -- the tuned rule baseline
    computes its own numbers, and the validator checks every value against the bounds
    either way. Only the LLM planners arrive here with the value left open.

    The directions are fixed and auditable:

    * **OGM interval** -- halve it while something is wrong (faster detection, more
      overhead), and relax it back towards the default when nothing is, so a mesh that
      has recovered does not keep paying for the emergency. Clamped to the bounds in
      the parameter table.
    * **Transmit power** -- raise towards the maximum only (see the module docstring:
      in this topology every reduction breaks links).
    * **Channel** -- the next allowed channel after the one the targets are on, so the
      choice is deterministic and a second attempt lands somewhere new.
    """
    if action.value is not None or action.is_no_action:
        return action

    targets = action.targets(network)
    if action.kind is ActionKind.SET_OGM_INTERVAL:
        current = max(
            (network.node(node_id).ogm_interval_s for node_id in targets), default=1.0
        )
        proposed = current / 2.0 if observation.anomaly else current * 2.0
        value = min(OGM_INTERVAL_MAX_S, max(OGM_INTERVAL_MIN_S, proposed))
        return Action(action.kind, action.target, round(value, 3), action.reason)

    if action.kind is ActionKind.SET_TX_POWER:
        current = min(
            (network.node(node_id).tx_power_dbm for node_id in targets), default=20.0
        )
        value = min(TX_POWER_MAX_DBM, max(TX_POWER_MIN_DBM, current + 3.0))
        return Action(action.kind, action.target, round(value, 2), action.reason)

    if action.kind is ActionKind.SET_CHANNEL:
        current = network.node(targets[0]).channel if targets else ALLOWED_CHANNELS[0]
        index = (ALLOWED_CHANNELS.index(current) + 1) % len(ALLOWED_CHANNELS)
        return Action(action.kind, action.target, ALLOWED_CHANNELS[index], action.reason)

    return action


# --- applying an approved action --------------------------------------------------


@dataclass
class ApplyOutcome:
    """What actually happened when an approved action was applied."""

    action: Action
    applied: bool
    changed_nodes: tuple[str, ...] = ()
    error: str = ""


def apply_action(
    network: MeshNetwork,
    blacklist: set[str],
    action: Action,
    local_blacklist: dict[str, set[str]] | None = None,
) -> ApplyOutcome:
    """Execute one approved action against the live mesh (box 5 of Fig. 1).

    The only place in the controller stack that writes to the network. It applies what
    it is given without re-checking safety: the validator has already judged the plan,
    and a second opinion here would make it impossible to measure what the validator
    contributes (H4). Illegal *values* still raise in ``MeshNetwork`` and are reported
    as an error rather than crashing the run.
    """
    if action.is_no_action:
        return ApplyOutcome(action, applied=False)

    targets = action.targets(network)
    try:
        if action.kind is ActionKind.SET_OGM_INTERVAL:
            for node_id in targets:
                network.set_ogm_interval(node_id, float(action.value))
        elif action.kind is ActionKind.SET_TX_POWER:
            for node_id in targets:
                network.set_tx_power(node_id, float(action.value))
        elif action.kind is ActionKind.SET_CHANNEL:
            for node_id in targets:
                network.set_channel(node_id, int(action.value))
        elif action.kind is ActionKind.BLACKLIST_NEIGHBOR:
            if action.owner is not None:
                # Local blacklist (amendment A11): the owner stops routing its own
                # traffic through the target. Nobody else's routing table changes,
                # which is the blast-radius difference H5c measures.
                if local_blacklist is None:
                    return ApplyOutcome(
                        action,
                        applied=False,
                        error="local blacklist action with nowhere to record it",
                    )
                local_blacklist.setdefault(action.owner, set()).update(targets)
            else:
                blacklist.update(targets)
        else:  # pragma: no cover - the enum has no other member
            return ApplyOutcome(action, applied=False, error=f"unknown {action.kind}")
    except (ValueError, KeyError) as error:
        return ApplyOutcome(action, applied=False, error=str(error))
    return ApplyOutcome(action, applied=True, changed_nodes=tuple(targets))


def actions_from_dicts(items: Sequence[dict[str, Any]]) -> tuple[Action, ...]:
    """Parse a planner's JSON action list, skipping anything not on the menu.

    Used by the LLM planners (D4): a model that invents an action type must not crash
    the run, and must not have its invention applied either. The skipped items are
    counted by the caller as a malformed-plan event.
    """
    actions: list[Action] = []
    for item in items:
        try:
            kind = ActionKind(str(item.get("kind", item.get("action", ""))).strip())
        except ValueError:
            continue
        value = item.get("value")
        if isinstance(value, str):
            try:
                value = float(value)
            except ValueError:
                value = None
        actions.append(
            Action(
                kind=kind,
                target=str(item.get("target", ALL_NODES)) or ALL_NODES,
                value=value,
                reason=str(item.get("reason", ""))[:300],
            )
        )
    return tuple(actions)
