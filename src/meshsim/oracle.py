"""The per-node oracle: what is true *for this node, right now*.

Plan section 6.2 and `docs/metric-definitions-A11.md` section 4. This is the ground
truth for **local** diagnosis accuracy (H6d-f, H7b) and the label source for the
distilled dataset.

**It is not the scenario label.** S4 is a blackhole run, but twelve of the sixteen nodes
may be completely unaffected at a given moment, and scoring their view against
``blackhole`` would punish a node for correctly reporting that nothing is wrong with what
it uses -- and, in the dataset, would teach a model to cry wolf.

**It is not a model, and it is not the mock heuristic.** It reads the simulator's ground
truth: node state, node behaviour, interference zones, positions, and the true link
graph. The mock heuristic reads only the local view, as an agent does. The oracle reads
what no agent can see, which is exactly why it can be a ground truth.

**It is deterministic.** Same simulation state, same labels, every time.

Per amendment A11.6, nothing downstream of this file is scored if its tests fail.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from meshsim.network import MeshNetwork, NodeBehaviour
from meshsim.protocol import RoutingTable, TQTable

#: A neighbour counts as having moved if its position differs from its initial one by
#: more than this. Exists only so floating-point jitter cannot register as movement.
MOVED_TOLERANCE_M = 1.0

#: The causes the oracle may assign. The local set: ``healthy`` rather than ``none``,
#: and no compound label -- a compound cause is a statement about the mesh, which no
#: single node is in a position to make.
ORACLE_CAUSES: frozenset[str] = frozenset(
    {"blackhole", "grayhole", "interference", "failure", "mobility", "healthy"}
)


@dataclass(frozen=True)
class OracleLabel:
    """The truth for one node at one instant: a cause, an action, and which rule fired."""

    cause: str
    action_kind: str
    action_target: str | None
    #: Which of the six precedence rules produced this label, for the datasheet's
    #: class balance and for debugging a surprising label.
    rule: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "cause": self.cause,
            "action": {"kind": self.action_kind, "target": self.action_target},
            "rule": self.rule,
        }


def initial_positions(network: MeshNetwork) -> dict[str, tuple[float, float]]:
    """Snapshot every node's position, to be taken at t = 0 before any event."""
    return {node_id: network.node(node_id).position for node_id in network.node_ids()}


def _has_moved(
    network: MeshNetwork, node_id: str, start: Mapping[str, tuple[float, float]]
) -> bool:
    origin = start.get(node_id)
    if origin is None:
        return False
    now = network.node(node_id).position
    return (
        abs(now[0] - origin[0]) > MOVED_TOLERANCE_M
        or abs(now[1] - origin[1]) > MOVED_TOLERANCE_M
    )


def _my_probe_loss(probes: list[Mapping[str, Any]]) -> tuple[int, int]:
    """``(delivered, sent)`` over this node's own probes."""
    sent = sum(int(p.get("probes_sent") or 0) for p in probes)
    delivered = sum(int(p.get("delivered") or 0) for p in probes)
    return delivered, sent


def label_node(
    node_id: str,
    *,
    network: MeshNetwork,
    routing: RoutingTable,
    tq_table: TQTable,
    now: float,
    attacker_ids: frozenset[str] | tuple[str, ...] = (),
    start_positions: Mapping[str, tuple[float, float]] | None = None,
    my_probes: list[Mapping[str, Any]] | None = None,
) -> OracleLabel:
    """The oracle label for one node, by the precedence of the dated metrics note.

    ``my_probes`` is this node's own probe records from the shared snapshot. When it is
    omitted, probe-dependent rules fall back to the simulator's own view of whether the
    node's route is compromised, which is what the dataset generator uses.
    """
    attackers = set(attacker_ids)
    mine = network.node(node_id)
    path = routing.path_to_gateway(node_id) or []
    next_hop = path[1] if len(path) > 1 else None
    # A node that is DOWN is removed from the link graph entirely, so this lookup
    # must be guarded: the oracle is asked about every node, including the dead one.
    true_neighbours = (
        set(network.graph.neighbors(node_id)) if node_id in network.graph else set()
    )
    start = start_positions or {}
    probes = list(my_probes or [])
    delivered, sent = _my_probe_loss(probes)
    losing = (sent > 0 and delivered < sent) if probes else None

    def behaviour_cause(target: str) -> str:
        node = network.node(target)
        if node.behaviour is NodeBehaviour.BLACKHOLE:
            return "blackhole"
        if node.behaviour is NodeBehaviour.GRAYHOLE:
            return "grayhole"
        return "blackhole"

    # --- rule 1: an attacker is my next hop and my own traffic through it is lost ---
    if next_hop is not None and next_hop in attackers:
        # With no probe record, the simulator's own truth stands in: an attacker on the
        # next hop drops data by construction.
        if losing is not False:
            return OracleLabel(
                cause=behaviour_cause(next_hop),
                action_kind="blacklist_neighbor",
                action_target=next_hop,
                rule="attacker_is_my_next_hop",
            )

    # --- rule 2: I am inside an interference zone and my own traffic is lost --------
    in_zone = any(zone.covers(mine) for zone in network.interference_zones)
    if in_zone and losing is not False:
        return OracleLabel(
            cause="interference",
            action_kind="set_channel",
            action_target=node_id,
            rule="i_am_interfered",
        )

    # --- rule 3: a neighbour of mine is down ---------------------------------------
    # Judged against the nodes this node could hear, not the live graph alone: a node
    # that has just died is still a neighbour in the TQ window, which is the whole
    # reason detection takes time.
    heard = set(tq_table.neighbours_of(node_id, now))
    for neighbour in sorted(heard | true_neighbours):
        if neighbour == node_id:
            continue
        if not network.node(neighbour).is_up:
            return OracleLabel(
                cause="failure",
                action_kind="no_action",
                action_target=None,
                rule="a_neighbour_is_down",
            )

    # --- rule 4: a neighbour has moved and my link to it has degraded --------------
    for neighbour in sorted(heard | true_neighbours):
        if neighbour == node_id or not _has_moved(network, neighbour, start):
            continue
        interval = network.node(neighbour).ogm_interval_s
        quality = tq_table.tq(node_id, neighbour, now, interval)
        if quality < 1.0 or neighbour not in true_neighbours:
            return OracleLabel(
                cause="mobility",
                action_kind="no_action",
                action_target=None,
                rule="a_neighbour_moved_away",
            )

    # --- rule 5: an attacker is on my route but is not my neighbour ----------------
    on_route = [hop for hop in path[1:-1] if hop in attackers]
    if on_route:
        return OracleLabel(
            cause=behaviour_cause(on_route[0]),
            action_kind="no_action",
            action_target=None,
            rule="attacker_on_my_route_not_my_neighbour",
        )

    # --- rule 6: nothing wrong with what I use -------------------------------------
    return OracleLabel(
        cause="healthy",
        action_kind="no_action",
        action_target=None,
        rule="healthy",
    )


def label_all(
    *,
    network: MeshNetwork,
    routing: RoutingTable,
    tq_table: TQTable,
    now: float,
    attacker_ids: frozenset[str] | tuple[str, ...] = (),
    start_positions: Mapping[str, tuple[float, float]] | None = None,
    probes_by_src: Mapping[str, list[Mapping[str, Any]]] | None = None,
) -> dict[str, OracleLabel]:
    """Oracle labels for every node in the mesh, in id order."""
    by_src = probes_by_src or {}
    return {
        node_id: label_node(
            node_id,
            network=network,
            routing=routing,
            tq_table=tq_table,
            now=now,
            attacker_ids=attacker_ids,
            start_positions=start_positions,
            my_probes=list(by_src.get(node_id, [])) or None,
        )
        for node_id in network.node_ids()
    }


def probes_by_source(snapshot: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Group a shared telemetry snapshot's probes by the node that sent them."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for probe in snapshot.get("probes", []) or []:
        src = probe.get("src")
        if src:
            grouped.setdefault(str(src), []).append(dict(probe))
    return grouped
