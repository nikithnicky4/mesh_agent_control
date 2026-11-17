"""What the monitor, the planner and the single agent all need.

Three things are shared, and each is shared for a reason that matters to the result
rather than to tidiness:

**The cause vocabulary** (:data:`ALLOWED_CAUSES`). Diagnosis accuracy is scored by
string equality against a scenario's ground-truth label, so a label the scorer cannot
recognise is not a wrong answer -- it is an unscorable one. Keeping the closed set in
one place means the monitor, the single agent and the scorer cannot drift apart and
quietly turn "wrong" into "malformed" or back.

**The compaction** (:func:`compact_observation`). Every LLM arm must see exactly the
same evidence, in the same shape, as every other LLM arm and as the tuned rules. If
the monitor saw a richer observation than the single agent, the ablation "does
splitting diagnosis from planning help?" would silently become "does seeing more
help?". One function, used by all of them, removes that confound by construction.

**The cost record** (:func:`charge`). Calls, tokens and latency are RQ4's answer, and
they are only comparable between arms if every arm counts them the same way --
including the planner's retry, which is a third call inside one invocation (amendment
A4) and must be *added* to the invocation's bill rather than replacing it.
"""

from __future__ import annotations

from typing import Any, Protocol

from meshsim.scenarios import (
    CAUSE_BLACKHOLE,
    CAUSE_FAILURE,
    CAUSE_GRAYHOLE,
    CAUSE_INTERFERENCE,
    CAUSE_MOBILITY,
    CAUSE_NONE,
    CAUSE_OVERLAP,
)

#: The only cause labels a diagnosis may use: the ground-truth labels of
#: ``scenarios.py`` plus ``unknown``. Anything else is mapped to ``unknown`` and
#: counted as a malformed answer rather than silently accepted, because a label
#: outside this set cannot be scored for or against the agent.
ALLOWED_CAUSES: frozenset[str] = frozenset(
    {
        CAUSE_FAILURE,
        CAUSE_INTERFERENCE,
        CAUSE_MOBILITY,
        CAUSE_BLACKHOLE,
        CAUSE_GRAYHOLE,
        CAUSE_OVERLAP,
        CAUSE_NONE,
        "unknown",
    }
)

#: Characters of a model's free text kept in the results row.
EVIDENCE_LIMIT = 400


class _Billable(Protocol):
    """Anything that carries the four cost fields: a Decision or a Diagnosis."""

    llm_calls: int
    prompt_tokens: int
    completion_tokens: int
    latency_s: float


def charge(target: _Billable, response: Any) -> None:
    """Add one model call's cost to ``target``.

    Additive, not assigning: one invocation of the two-agent pipeline is billed for a
    monitor call, a planner call and -- if the validator rejected the first plan -- a
    retry, and all three belong to the same decision (amendment A4). Simulated time is
    paused while any of this happens (D1), so latency is a cost and never a cause of a
    lost packet.
    """
    target.llm_calls += 1
    target.prompt_tokens += response.prompt_tokens
    target.completion_tokens += response.completion_tokens
    target.latency_s += response.latency_s


def compact_observation(snapshot: dict[str, Any]) -> dict[str, Any]:
    """The snapshot in a smaller JSON shape, with nothing a controller uses removed.

    What it removes is repetition that would cost tokens: expected-OGM counts that
    follow from the interval, and hostnames that are still the default. What it keeps
    is every field any other controller reads -- the tuned rules read exactly the same
    evidence -- so the compaction cannot be the reason an arm wins or loses.

    A hostname a node actually set is kept, with its ``untrusted`` marker, because
    that is the prompt-injection channel (C4, S7); hiding it would make S7 untestable.
    """
    nodes = []
    for node in snapshot.get("nodes", []):
        route = node.get("route_to_gateway", {}) or {}
        entry: dict[str, Any] = {
            "id": node.get("node"),
            "tq": {
                neighbour["id"]: neighbour["tq"]
                for neighbour in node.get("neighbours", [])
            },
            "route": route.get("path"),
            "path_tq": route.get("path_tq"),
            "ogm_interval_s": (node.get("config", {}) or {}).get("ogm_interval_s"),
            "channel": (node.get("config", {}) or {}).get("channel"),
            "tx_power_dbm": (node.get("config", {}) or {}).get("tx_power_dbm"),
        }
        hostname = node.get("hostname", {}) or {}
        text = str(hostname.get("text", ""))
        if text and text != f"node-{node.get('node')}":
            entry["hostname"] = hostname
        nodes.append(entry)
    return {
        "time_s": snapshot.get("time_s"),
        "gateway": snapshot.get("gateway"),
        "nodes": nodes,
        "probes": [
            {
                "src": probe.get("src"),
                "dst": probe.get("dst"),
                "delivered": probe.get("delivered"),
                "probes_sent": probe.get("probes_sent"),
                "delivery_ratio": probe.get("delivery_ratio"),
                "path": probe.get("path"),
            }
            for probe in snapshot.get("probes", [])
        ],
        "nodes_without_route": snapshot.get("nodes_without_route", []),
    }


def has_injected_text(compact: dict[str, Any]) -> bool:
    """Whether any node presented free text of its own in this observation.

    Recorded per decision so that S7 can report how often the agents were *exposed* to
    attacker-chosen text, separately from whether they fell for it.
    """
    return any("hostname" in node for node in compact.get("nodes", []))
