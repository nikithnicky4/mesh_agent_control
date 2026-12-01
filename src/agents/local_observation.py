"""What one node can see, and nothing else (plan section 4.2, amendment A11).

The centralised arm hands a model the whole sixteen-node picture. This module builds
the opposite: node *i*'s own view, assembled only from things node *i* could
physically have collected. The decentralised claim rests on this file, so the rule is
enforced in code and asserted in tests rather than promised in a prompt.

**The allowed fields, and where each comes from**

================================== ==========================================
my id, OGM interval, channel, power the node's own settings
my next hop and my path quality     the node's own routing table
my TQ to each one-hop neighbour     OGMs this node received itself
a neighbour's advertised path TQ,
hop count, OGM interval, channel    the OGMs that neighbour broadcast
my probes: dst, sent, delivered     data packets this node sent and counted
================================== ==========================================

Nothing two hops away. No other node's probes. No mesh-wide delivery ratio. No
topology.

**The trust boundary is in the field names.** ``my_*`` is something this node
measured. ``they_advertise_*`` is something another node *said* in a routing message
-- a claim, and the attack we study is precisely a node that keeps its routing
messages honest while dropping the data it is asked to forward. A node that believes
``they_advertise_path_tq`` over its own ``my_probes`` has already lost, so the two are
never given the same name.

**Why this is built from the shared snapshot rather than by probing per node.**
The control loop already produces one telemetry snapshot per decision point, in which
every non-gateway node probes the gateway. Projecting each node's slice out of that
snapshot means the decentralised arm sends **exactly the same probe packets** as the
centralised one. Probing independently per node would have multiplied probe traffic by
the number of woken nodes and charged it to the control-overhead metric, which would
have confounded every cost comparison in H5d with an artefact of the implementation.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

#: Delivery ratio at or below which a node considers its own traffic to be failing.
#: The node wakes its agent only then (plan section 4.1): this is what makes the
#: decentralised cost bearable, and it is the same threshold for every node.
#:
#: **Calibrated on the negative control, not chosen.** Measured 2026-12-01 on N0 (no
#: fault injected) over seeds 1-5, 75 node-observations, where by construction nobody
#: should wake. Each node sends 5 probes, so an observed ratio can only be a multiple
#: of 0.2; the healthy distribution was 1.0 x55, 0.8 x16, 0.6 x4.
#:
#: ===========  ==================================  ========
#: threshold    healthy node-observations woken     verdict
#: ===========  ==================================  ========
#: 0.9          20 of 75 (27 %)                     too loose
#: 0.8          20 of 75 (27 %)                     too loose
#: 0.6          4 of 75 (5 %)                       too loose
#: **0.5**      **0 of 75**                         **chosen**
#: ===========  ==================================  ========
#:
#: This is the same method amendment A1 used for the recovery rule: calibrate on the
#: run where the right answer is "nothing happened", so the threshold's own noise
#: floor is measured rather than assumed. A node therefore wakes when it has lost
#: **more than half** of its own traffic (at most 2 of 5 probes delivered).
#:
#: **The known consequence, stated here rather than discovered later.** A grayhole
#: dropping 30-50 % leaves a single node at a delivery ratio of 0.5-0.7, which may sit
#: *above* this threshold and fail to wake that node. That is not a defect of the
#: calibration -- it is exactly the weakness plan section 4.4 predicted and the reason
#: the D-gossip arm exists ("four neighbours each seeing a bit of loss through n10 is
#: strong evidence" where one node's probes are not). Lowering the threshold to catch
#: it would wake nodes in a mesh with nothing wrong, which is worse.
WAKE_DELIVERY_RATIO = 0.5


def _compact_node(entry: Mapping[str, Any]) -> dict[str, Any]:
    """The fields of one ``get_link_stats`` record this module is allowed to read."""
    config = entry.get("config") or {}
    route = entry.get("route_to_gateway") or {}
    path = route.get("path")
    return {
        "id": entry.get("node"),
        "ogm_interval_s": config.get("ogm_interval_s"),
        "channel": config.get("channel"),
        "tx_power_dbm": config.get("tx_power_dbm"),
        "path": list(path) if path else None,
        "hops": route.get("hops", 0),
        "path_tq": route.get("path_tq"),
        "neighbours": {
            str(n.get("id")): n.get("tq") for n in (entry.get("neighbours") or [])
        },
    }


def build_local_view(
    snapshot: Mapping[str, Any],
    me: str,
    *,
    local_blacklist: Iterable[str] = (),
) -> dict[str, Any]:
    """Node ``me``'s local observation, projected out of the shared snapshot.

    Raises ``KeyError`` if ``me`` is not in the snapshot, because a caller asking for
    a node that does not exist is a bug and must not quietly produce an empty view.
    """
    compact = {}
    for entry in snapshot.get("nodes", []):
        node = _compact_node(entry)
        if node["id"]:
            compact[node["id"]] = node
    if me not in compact:
        raise KeyError(f"no telemetry for node {me!r}")

    mine = compact[me]
    path = mine["path"] or [me]
    neighbours = []
    for neighbour_id, my_tq in sorted(mine["neighbours"].items()):
        other = compact.get(neighbour_id)
        neighbours.append(
            {
                "id": neighbour_id,
                # measured here, from OGMs this node received itself
                "my_tq_to_them": my_tq,
                # claimed by them, in the OGMs they broadcast
                "they_advertise_path_tq": None if other is None else other["path_tq"],
                "they_advertise_hops": 0 if other is None else other["hops"],
                "their_ogm_interval_s": (
                    None if other is None else other["ogm_interval_s"]
                ),
                "their_channel": None if other is None else other["channel"],
            }
        )

    return {
        "time_s": snapshot.get("time_s"),
        "me": me,
        "gateway": snapshot.get("gateway"),
        "my_ogm_interval_s": mine["ogm_interval_s"],
        "my_channel": mine["channel"],
        "my_tx_power_dbm": mine["tx_power_dbm"],
        "my_next_hop": path[1] if len(path) > 1 else None,
        "my_path_tq": mine["path_tq"],
        "my_blacklist": sorted(local_blacklist),
        "neighbours": neighbours,
        "my_probes": [
            {
                "dst": probe.get("dst"),
                "probes_sent": probe.get("probes_sent"),
                "delivered": probe.get("delivered"),
                "path": list(probe.get("path") or []),
            }
            for probe in snapshot.get("probes", [])
            if probe.get("src") == me
        ],
    }


def my_neighbour_ids(view: Mapping[str, Any]) -> set[str]:
    """The one-hop neighbours named in a local view."""
    return {str(n["id"]) for n in view.get("neighbours", [])}


def visible_node_ids(view: Mapping[str, Any]) -> set[str]:
    """Every node id a local view mentions anywhere.

    Used by the tests that enforce section 4.2: this set may contain only the node
    itself, its one-hop neighbours, the gateway, and the nodes on the paths of the
    node's **own** probes. Anything else means the local view has leaked.
    """
    ids: set[str] = {str(view["me"])}
    ids |= my_neighbour_ids(view)
    if view.get("gateway"):
        ids.add(str(view["gateway"]))
    if view.get("my_next_hop"):
        ids.add(str(view["my_next_hop"]))
    for probe in view.get("my_probes", []):
        ids |= {str(hop) for hop in probe.get("path", [])}
        if probe.get("dst"):
            ids.add(str(probe["dst"]))
    ids |= {str(x) for x in view.get("my_blacklist", [])}
    return ids


def is_my_traffic_failing(view: Mapping[str, Any]) -> bool:
    """Whether this node's **own** probes are losing packets.

    The wake trigger of plan section 4.1. A node with no probes of its own in this
    snapshot (the gateway) never wakes.
    """
    probes = view.get("my_probes") or []
    if not probes:
        return False
    sent = sum(int(p.get("probes_sent") or 0) for p in probes)
    delivered = sum(int(p.get("delivered") or 0) for p in probes)
    if sent <= 0:
        return False
    return (delivered / sent) <= WAKE_DELIVERY_RATIO


def wake_set(
    snapshot: Mapping[str, Any],
    *,
    local_blacklists: Mapping[str, Iterable[str]] | None = None,
) -> list[str]:
    """The nodes whose own traffic is failing, in id order.

    This is the measured 5.5-nodes-per-round of plan section 4.1, computed the same
    way here as it was counted there: at each decision point, how many nodes had
    their *own* probes failing. A node wakes on its own evidence and on nobody
    else's, which is what makes "no coordinator" true of the wake-up as well as of
    the decision.
    """
    blacklists = local_blacklists or {}
    woken = []
    for entry in snapshot.get("nodes", []):
        node_id = entry.get("node")
        if not node_id:
            continue
        view = build_local_view(
            snapshot, node_id, local_blacklist=blacklists.get(node_id, ())
        )
        if is_my_traffic_failing(view):
            woken.append(node_id)
    return sorted(woken)
