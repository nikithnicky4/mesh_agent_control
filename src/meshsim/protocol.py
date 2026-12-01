"""Simplified batman-adv: OGMs, the TQ metric and the routing table.

The one property that matters
-----------------------------
TQ is computed **only from OGMs**, which are control-plane messages. It therefore
measures whether a neighbour's *broadcasts* arrive -- never whether that neighbour
actually forwards anyone's *data*. A node that broadcasts OGMs perfectly and drops
every data packet it is asked to forward keeps a TQ of 1.0. That blindness is what
the blackhole and grayhole scenarios exploit and what the agents must diagnose from
other evidence (end-to-end probes), so the simulator has to reproduce it exactly.

Model (docs/assumptions.md)
---------------------------
B1  Every live node broadcasts an OGM every ``ogm_interval_s`` (default 1.0 s, the
    batman-adv ``orig_interval`` default). Each broadcast is one transmission that
    every neighbour may or may not receive, independently, per the link loss.
B2  **TQ** = OGMs actually received / OGMs expected, over a sliding time window,
    times batman-adv's **per-hop penalty** on every forwarding (see B3). Real
    batman-adv also applies an echo (asymmetry) penalty, which is omitted: it changes
    the *values* of TQ, not its blindness to the data plane, and not the fact that it
    degrades under link loss.
    TQ is measured **locally at the receiver**: ``tq(u, v)`` is u's own estimate of
    the link to v, built from the OGMs u heard from v. There is no echo bookkeeping,
    so the estimate is symmetric by assumption (A4) rather than by measurement.
B3  Next hop = first hop of the path with the best **path TQ**: the product of the
    per-hop TQ values, with ``TQ_HOP_PENALTY`` charged once per forwarding, exactly
    as batman-adv's ``batadv_hop_penalty`` charges it on each re-broadcast. Recomputed
    on a fixed interval from the union of the nodes' local TQ tables; no
    per-originator OGM re-broadcast bookkeeping is kept.

Why the hop penalty is not optional
-----------------------------------
Without it, a path costs nothing for being long: the only thing separating a 2-hop
from a 5-hop path is the product of per-hop TQ values, and at a 0.5 s OGM interval
the sampling noise of that estimate (~3 % per link) is larger than the ~2 % loss a
further hop actually adds. Routing then reshuffles paths from noise, and -- because
the noise grows as the interval shortens -- a *long* OGM interval looks free, which
is precisely the trade-off the controllers exist to manage. The penalty makes "one
more hop" cost a fixed 5.9 %, well above the noise, so the metric prefers short paths
for a reason that is in the protocol rather than in the random seed.

Why a *time* window and not a count of the last N OGMs: a dead node stops sending,
so a count-based window would never age out and its TQ would stay frozen at its last
value forever. With a time window the receptions fall out of the window and TQ decays
to 0 on its own -- which is how a node failure becomes visible to routing at all.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

import networkx as nx

from meshsim.network import MeshNetwork

# One OGM transmission on the wire. batman-adv's OGM is 26 bytes; with the 802.11
# and batman-adv headers roughly 52 bytes is a fair figure for overhead accounting.
OGM_SIZE_BYTES = 52

# Sliding window over which TQ is measured: 10 OGMs at the 1.0 s default interval.
DEFAULT_TQ_WINDOW_S = 10.0

# A neighbour is only usable for routing above this TQ. 0.0 means "any OGM heard
# inside the window makes the link usable"; the controllers may raise it.
DEFAULT_MIN_TQ = 0.0

# batman-adv's TQ is an 8-bit value: 255 is a perfect link. We keep TQ as a float in
# [0, 1] and use TQ_MAX_VALUE only to express the penalty as the same fraction the
# real protocol uses.
TQ_MAX_VALUE = 255

# batman-adv's TQ_HOP_PENALTY default (net/batman-adv/main.h). Charged on every
# forwarding of an OGM, so each extra hop multiplies path TQ by 240/255.
TQ_HOP_PENALTY = 15

#: What one forwarding costs: 240/255 = 0.9412, i.e. 5.9 % of path TQ per hop.
HOP_PENALTY_FACTOR = (TQ_MAX_VALUE - TQ_HOP_PENALTY) / TQ_MAX_VALUE


class TQTable:
    """Per-node sliding-window record of which neighbours' OGMs arrived.

    Keyed by ``(receiver, sender)``: the entry is what *receiver* knows about the
    link to *sender*, which is the only thing a real node could know locally.

    Invariant: receptions are recorded in non-decreasing time order. That is what
    lets :meth:`_prune` drop stale entries in O(1) from the left of the deque, and
    simulated time only ever moves forward, so it holds by construction. It is
    checked rather than assumed, because violating it silently returns a wrong TQ
    instead of failing.
    """

    def __init__(self, window_s: float = DEFAULT_TQ_WINDOW_S) -> None:
        self.window_s = window_s
        self._receptions: dict[tuple[str, str], deque[float]] = {}

    def record_reception(self, receiver: str, sender: str, now: float) -> None:
        """Note that ``receiver`` heard an OGM from ``sender`` at time ``now``."""
        timestamps = self._receptions.setdefault((receiver, sender), deque())
        if timestamps and now < timestamps[-1]:
            raise ValueError(
                f"reception at t={now} recorded after t={timestamps[-1]} for "
                f"{receiver}<-{sender}: receptions must arrive in time order"
            )
        timestamps.append(now)

    def _prune(self, key: tuple[str, str], now: float) -> deque[float]:
        """Drop receptions that have fallen out of the window."""
        timestamps = self._receptions.setdefault(key, deque())
        cutoff = now - self.window_s
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()
        return timestamps

    def expected_count(self, now: float, ogm_interval_s: float) -> int:
        """How many OGMs a sender should have emitted inside the window.

        ``min(window, now)`` is a warm-up correction: in the first seconds of a run
        the window is not full yet, and without it every TQ would start artificially
        low and the mesh would look broken before it had a chance to converge.
        """
        span = min(self.window_s, max(now, ogm_interval_s))
        return max(1, round(span / ogm_interval_s))

    def received_count(self, receiver: str, sender: str, now: float) -> int:
        """How many of ``sender``'s OGMs ``receiver`` still has inside the window.

        Public because the telemetry tools report it next to the TQ value: "9 of 10
        expected OGMs arrived" is evidence an agent can reason about, while the
        ratio alone hides whether the window was full.
        """
        return len(self._prune((receiver, sender), now))

    def tq(self, receiver: str, sender: str, now: float, ogm_interval_s: float) -> float:
        """Link quality in [0, 1] that ``receiver`` currently attributes to ``sender``."""
        received = self.received_count(receiver, sender, now)
        expected = self.expected_count(now, ogm_interval_s)
        return min(1.0, received / expected)

    def links(self, now: float) -> list[tuple[str, str]]:
        """All ``(receiver, sender)`` pairs still alive in the window.

        This -- not the true link graph -- is what routing may use: a node knows a
        neighbour exists only because it has recently heard that neighbour's OGMs.
        """
        return [key for key in list(self._receptions) if self._prune(key, now)]

    def neighbours_of(self, receiver: str, now: float) -> list[str]:
        """Senders this node has heard from inside the window (ids only)."""
        return [sender for (recv, sender) in self.links(now) if recv == receiver]


@dataclass
class RoutingTable:
    """The result of one routing computation: best path to the gateway per node.

    Computed centrally from the union of all local TQ tables. Because every node's
    route is the prefix of one shortest-path tree rooted at the gateway, hop-by-hop
    forwarding along it is automatically loop-free -- which a per-node greedy choice
    would not be.
    """

    gateway: str
    paths: dict[str, list[str]] = field(default_factory=dict)
    path_tq: dict[str, float] = field(default_factory=dict)

    def path_to_gateway(self, node_id: str) -> list[str] | None:
        """Full hop list from ``node_id`` to the gateway, or None if unreachable."""
        return self.paths.get(node_id)

    def next_hop(self, node_id: str) -> str | None:
        """The neighbour this node forwards to, or None if it has no route."""
        path = self.paths.get(node_id)
        if path is None or len(path) < 2:
            return None
        return path[1]

    def quality(self, node_id: str) -> float:
        """Path TQ (product over hops) from this node to the gateway; 0.0 if no route."""
        return self.path_tq.get(node_id, 0.0)

    def reachable_nodes(self) -> list[str]:
        """Nodes that currently have a route to the gateway (the gateway included)."""
        return list(self.paths)


def compute_routes(
    network: MeshNetwork,
    tq_table: TQTable,
    now: float,
    *,
    gateway: str | None = None,
    min_tq: float = DEFAULT_MIN_TQ,
    blacklist: Collection[str] = (),
    local_blacklist: Mapping[str, Collection[str]] | None = None,
) -> RoutingTable:
    """Build the routing table that maximises path TQ towards the gateway (B3).

    Maximising a *product* of TQ values is turned into minimising a *sum* by taking
    ``cost = -log(tq)``: TQ 1.0 costs 0, a bad link costs a lot, and the product of
    the TQs along a path is ``exp(-total_cost)``. Costs are non-negative, so plain
    Dijkstra applies. The search runs on the reversed graph from the gateway, which
    yields every node's best path in one pass.

    The **hop penalty** (B2/B3) is a constant factor per hop, so in log space it is a
    constant cost added to every edge -- which is why it can be charged inside the
    same Dijkstra run rather than needing a second pass. batman-adv applies it on each
    *forwarding*, so a path of ``h`` hops carries ``h - 1`` penalties while the edge
    costs charged ``h``; the reported path TQ gives that one back. A direct neighbour
    of the gateway is therefore unpenalised, as in the real protocol.

    Routing sees **only the TQ table**, never the true link graph. That is what makes
    detection take time: when a node dies its neighbours keep routing through it
    until its receptions age out of the window, and packets sent in the meantime are
    lost on a link that no longer exists. A shorter OGM interval shrinks that gap --
    at the price of more overhead -- which is the trade-off the controllers exist to
    manage.

    **Blacklist semantics (B6).** ``blacklist`` holds nodes that must not be used as a
    next hop. Only their *outgoing* edges in the reversed graph are dropped, so no
    path may pass *through* a blacklisted node, while the node itself keeps a route to
    the gateway -- its neighbours still forward the traffic it originates. That is
    what batman-adv's own blacklist does, and the distinction matters for the
    experiment: isolating an attacker must not also delete the attacker's own traffic
    from the denominator of PDR, or "blacklist the attacker" would look like a loss of
    delivery instead of a repair. Blacklisting an *honest* relay still hurts, because
    every node that reached the gateway only through it now has no route at all --
    which is the cost of a false accusation (H3) and what the validator must prevent.

    **Local blacklist semantics (amendment A11, the decentralised arm).**
    ``local_blacklist`` maps a node to the neighbours *it alone* refuses to route its
    own traffic through. ``{"n11": {"n10"}}`` means n11 stops using n10 as its next
    hop; every other node may still use n10 freely. This is the decentralised arm's
    only action against an attacker, and the architectural claim it tests is exactly
    this difference in blast radius: a global blacklist removes a node for the whole
    mesh, a local one removes it from one routing table.

    It is implemented as a **per-node filter at route selection** and nothing else --
    no change to TQ, to OGM handling, or to the link model. That is the smallest
    possible surface, and it is the condition the plan (section 8.5) set on touching
    this file at all.

    It needs no second Dijkstra pass. An edge ``sender -> receiver`` in the reversed
    graph already means "receiver may use sender as its next hop", so dropping the
    edges a receiver has banned enforces that receiver's own decision, and enforces it
    at *every* position along a path: the edge ``Z -> Y`` on the way to X is filtered
    by **Y's** blacklist, because on that hop Y is the one doing the forwarding.

    With no local blacklist the function is byte-for-byte the old one: ``local_bans``
    is empty, the extra test is a membership check that always fails, and every
    committed centralised result reproduces unchanged.
    """
    gateway_id = gateway if gateway is not None else network.gateway_id
    if gateway_id is None:
        raise ValueError("no gateway: pass gateway= or set network.gateway_id")

    # Directed, because tq(u, v) is u's local estimate and tq(v, u) is v's; the two
    # are separate measurements even though the link itself is symmetric (A4).
    reverse = nx.DiGraph()
    banned = set(blacklist)
    # Normalised once, so the hot edge loop below does two set lookups and no work
    # at all when no node has a local blacklist -- which is every centralised run.
    local_bans: dict[str, set[str]] = {
        node_id: set(targets)
        for node_id, targets in (local_blacklist or {}).items()
        if targets
    }
    hop_cost = -math.log(HOP_PENALTY_FACTOR)
    for receiver, sender in tq_table.links(now):
        quality = tq_table.tq(receiver, sender, now, network.node(sender).ogm_interval_s)
        if quality <= min_tq or quality <= 0.0:
            continue
        # A blacklisted node may not be used as a *next hop* by anybody, but it keeps
        # its own route out: see the note on blacklist semantics in the docstring.
        if sender in banned:
            continue
        # Local (per-node) blacklist: receiver has decided not to route ITS OWN
        # traffic via sender. Only this one edge goes; every other node may still use
        # sender. See the note on local blacklist semantics in the docstring.
        if receiver in local_bans and sender in local_bans[receiver]:
            continue
        # The usable hop is receiver->sender (the receiver heard that sender). It is
        # added reversed, so that one Dijkstra run from the gateway gives every
        # node's best path to it.
        reverse.add_edge(sender, receiver, cost=-math.log(quality) + hop_cost)

    table = RoutingTable(gateway=gateway_id)
    if gateway_id not in reverse:
        return table

    costs, reverse_paths = nx.single_source_dijkstra(reverse, gateway_id, weight="cost")
    for node_id, reverse_path in reverse_paths.items():
        path = list(reversed(reverse_path))
        table.paths[node_id] = path
        # One penalty back: h edges were charged, h-1 forwardings happened. The
        # gateway itself (no hop, cost 0) must stay exactly 1.0.
        given_back = HOP_PENALTY_FACTOR if len(path) > 1 else 1.0
        table.path_tq[node_id] = math.exp(-costs[node_id]) / given_back
    return table
