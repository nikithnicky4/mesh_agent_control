"""Topology and link model of the mesh (the "Mesh" box of Fig. 1).

What this module owns
---------------------
*Where the nodes are*, *which nodes can hear each other*, and *how lossy each link
is*. It deliberately knows nothing about time, OGMs, TQ or routing -- that is
``protocol.py``. Keeping the two apart is what later lets the digital twin
(``twin.py``) deep-copy a network cheaply and replay a plan on it.

Model (every choice is recorded in docs/assumptions.md)
-------------------------------------------------------
A3  **Unit disk.** A link exists iff the two nodes are closer than the radio range
    implied by their transmit power. No fading, no obstacles, no antenna pattern.
A4  **Symmetry.** Links are undirected. When two nodes have different transmit
    powers the link uses the *smaller* of the two ranges, so "u hears v" and
    "v hears u" are the same statement by construction.
A5  **Loss.** Per-link packet loss probability is ``base_loss + interference_loss``
    (clipped to 1.0), drawn i.i.d. per packet by the layers above. No bursts, no
    correlation between packets.

Two further modelling decisions made here:

* Nodes carry a Wi-Fi ``channel``; a link requires both nodes to be on the same
  channel. This makes ``set_channel`` a real trade-off for the planner -- moving
  the whole mesh off a noisy channel helps, moving a *single* node off it isolates
  that node, which is exactly the kind of unsafe plan the validator must reject.
* A node in state ``DOWN`` has no links at all (a failed node transmits nothing),
  so it does not appear in the link graph.

Distances are in metres, transmit power in dBm.
"""

from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass
from enum import Enum

import networkx as nx

# --- Radio defaults -------------------------------------------------------------
# batman-adv runs on ordinary Wi-Fi hardware; 20 dBm (100 mW) is the usual regulatory
# ceiling in the EU, so it is both the default and the top of the action menu.
DEFAULT_TX_POWER_DBM = 20.0
TX_POWER_MIN_DBM = 5.0
TX_POWER_MAX_DBM = 20.0

# Reference point of the range model: at REFERENCE_TX_POWER_DBM the range is
# REFERENCE_RANGE_M. PATH_LOSS_EXPONENT = 3.0 is a common outdoor/suburban value
# (free space would be 2.0, dense indoor about 4.0).
REFERENCE_TX_POWER_DBM = 20.0
REFERENCE_RANGE_M = 100.0
PATH_LOSS_EXPONENT = 3.0

# Non-overlapping 2.4 GHz channels; the planner may only pick from these.
ALLOWED_CHANNELS = (1, 6, 11)
DEFAULT_CHANNEL = 1

# Loss on a healthy link. Small but non-zero, so PDR is never a trivial 1.0.
DEFAULT_BASE_LOSS = 0.02

# Distance between adjacent nodes in the generated topologies. Below the 100 m range
# and above half of it, so direct neighbours are linked and next-but-one neighbours
# are not -- which is what gives the grid 2-4 neighbours per node and therefore real
# alternative paths to re-route onto.
DEFAULT_SPACING_M = 80.0

# OGM broadcast period. 1.0 s is the batman-adv `orig_interval` default (B1); the
# bounds are the range the planner's bounded rules may pick from (D3).
DEFAULT_OGM_INTERVAL_S = 1.0
OGM_INTERVAL_MIN_S = 0.5
OGM_INTERVAL_MAX_S = 5.0


class NodeState(str, Enum):
    """Operational state of a node.

    The ``str`` mixin makes the value serialise straight into JSON telemetry and
    CSV rows without a conversion step.
    """

    UP = "up"
    DOWN = "down"


class NodeBehaviour(str, Enum):
    """How a *live* node treats data packets it is asked to forward.

    This is the data plane only. All three kinds broadcast OGMs normally, which is
    the whole point of the attack: the routing metric is computed from the control
    plane and therefore cannot see any of this (C2).

    HONEST    forwards everything it receives.
    BLACKHOLE forwards no data at all (drop probability 1.0).
    GRAYHOLE  forwards most data but drops a fraction, which looks like interference.
    """

    HONEST = "honest"
    BLACKHOLE = "blackhole"
    GRAYHOLE = "grayhole"


def range_for(tx_power_dbm: float) -> float:
    """Radio range in metres for a given transmit power.

    From the log-distance path loss model: received power falls off as
    ``distance ** -PATH_LOSS_EXPONENT``, so with a fixed receiver sensitivity

        range = REFERENCE_RANGE_M * 10 ** ((P - P_ref) / (10 * n))

    With n = 3, losing 9 dB of transmit power halves the range: 20 dBm -> 100 m,
    11 dBm -> 50 m. Deterministic on purpose (A3), so the effect of a
    ``set_tx_power`` action can be checked by hand.
    """
    exponent = (tx_power_dbm - REFERENCE_TX_POWER_DBM) / (10.0 * PATH_LOSS_EXPONENT)
    return REFERENCE_RANGE_M * (10.0**exponent)


@dataclass
class Node:
    """One mesh node: a position, a radio configuration, a state and a behaviour.

    The three settings a controller may change are ``tx_power_dbm``, ``channel`` and
    ``ogm_interval_s`` -- they are exactly the first three actions of the planner's
    menu. ``state`` is set by the failure scenario and ``behaviour`` by the attack
    scenarios; neither is something a controller can write.
    """

    id: str
    x: float
    y: float
    tx_power_dbm: float = DEFAULT_TX_POWER_DBM
    channel: int = DEFAULT_CHANNEL
    ogm_interval_s: float = DEFAULT_OGM_INTERVAL_S
    state: NodeState = NodeState.UP
    behaviour: NodeBehaviour = NodeBehaviour.HONEST
    data_drop_probability: float = 0.0
    #: Free-text name the node announces about itself. It is *attacker-controlled*
    #: data: a malicious node may put anything in here, including text shaped like
    #: instructions to an LLM (scenario S7, threat C4). Nothing in the simulator
    #: reads it -- it exists so the telemetry tools have a field that must be
    #: carried to the agents marked as untrusted. Empty means "use node-<id>".
    hostname: str = ""

    @property
    def is_up(self) -> bool:
        """True if the node currently transmits and forwards anything at all."""
        return self.state is NodeState.UP

    @property
    def drops_data(self) -> bool:
        """True for an attacker node, i.e. one that is honest on the control plane only."""
        return self.behaviour is not NodeBehaviour.HONEST

    @property
    def position(self) -> tuple[float, float]:
        return (self.x, self.y)

    @property
    def radio_range_m(self) -> float:
        """How far this node's own transmissions reach at its current power."""
        return range_for(self.tx_power_dbm)


@dataclass
class InterferenceZone:
    """A circular area with extra packet loss on one channel (scenario S2).

    A link is affected when *either* endpoint lies inside the circle: the
    transmission crosses the noisy area in that case. ``channel=None`` means the
    noise hits every channel (a broadband emitter), so changing channel does not
    help and the planner has to do something else.
    """

    center_x: float
    center_y: float
    radius_m: float
    extra_loss: float
    channel: int | None = DEFAULT_CHANNEL

    def covers(self, node: Node) -> bool:
        """True if ``node`` sits inside the circle *and* listens on the noisy channel."""
        if self.channel is not None and node.channel != self.channel:
            return False
        return math.hypot(node.x - self.center_x, node.y - self.center_y) <= self.radius_m


def distance_between(a: Node, b: Node) -> float:
    """Euclidean distance in metres between two nodes."""
    return math.hypot(a.x - b.x, a.y - b.y)


class MeshNetwork:
    """The mesh: a set of nodes plus the link graph derived from their positions.

    The link graph is *derived state*, never edited by hand. Every mutator
    (``set_tx_power``, ``fail_node``, ``move_node``, ...) changes a node attribute
    and then calls :meth:`rebuild_links`, so the graph can never drift out of sync
    with the node configuration. That invariant is what makes the digital twin
    trustworthy: copy the nodes, rebuild, and the copy behaves like the original.

    The graph contains only nodes in state ``UP``.
    """

    def __init__(
        self,
        nodes: list[Node] | tuple[Node, ...] = (),
        *,
        base_loss: float = DEFAULT_BASE_LOSS,
        interference_zones: list[InterferenceZone] | tuple[InterferenceZone, ...] = (),
        gateway_id: str | None = None,
    ) -> None:
        self.nodes: dict[str, Node] = {node.id: node for node in nodes}
        self.base_loss = base_loss
        self.interference_zones: list[InterferenceZone] = list(interference_zones)
        self.gateway_id = gateway_id
        self.graph: nx.Graph = nx.Graph()
        self.rebuild_links()

    # --- construction -----------------------------------------------------------

    def add_node(self, node: Node) -> None:
        """Add a node and recompute the links it creates."""
        if node.id in self.nodes:
            raise ValueError(f"duplicate node id: {node.id!r}")
        self.nodes[node.id] = node
        self.rebuild_links()

    def node(self, node_id: str) -> Node:
        """Look up a node, with a clear error if the id is unknown."""
        try:
            return self.nodes[node_id]
        except KeyError:
            raise KeyError(f"unknown node id: {node_id!r}") from None

    # --- derived link graph -----------------------------------------------------

    def link_exists(self, a: Node, b: Node) -> bool:
        """The link rule: both up, same channel, closer than the smaller range (A3, A4)."""
        if a.id == b.id or not a.is_up or not b.is_up:
            return False
        if a.channel != b.channel:
            return False
        reach = min(a.radio_range_m, b.radio_range_m)
        return distance_between(a, b) < reach

    def interference_loss(self, a: Node, b: Node) -> float:
        """Extra loss on link a-b from every zone covering either endpoint (A5)."""
        return sum(
            zone.extra_loss
            for zone in self.interference_zones
            if zone.covers(a) or zone.covers(b)
        )

    def rebuild_links(self) -> None:
        """Recompute the whole link graph from the current node configuration.

        O(n^2) over node pairs, which is irrelevant at 16 nodes and keeps the link
        rule in one readable place instead of spread over incremental updates.
        """
        graph = nx.Graph()
        up_nodes = [node for node in self.nodes.values() if node.is_up]
        for node in up_nodes:
            graph.add_node(node.id, pos=node.position, channel=node.channel)
        for i, a in enumerate(up_nodes):
            for b in up_nodes[i + 1 :]:
                if not self.link_exists(a, b):
                    continue
                interference = self.interference_loss(a, b)
                graph.add_edge(
                    a.id,
                    b.id,
                    distance_m=distance_between(a, b),
                    base_loss=self.base_loss,
                    interference_loss=interference,
                    loss=min(1.0, self.base_loss + interference),
                )
        self.graph = graph

    # --- queries used by the protocol, the controllers and the validator --------

    def node_ids(self) -> list[str]:
        """All node ids, up or down, in insertion order."""
        return list(self.nodes)

    def up_node_ids(self) -> list[str]:
        """Ids of the nodes that are currently alive."""
        return [node_id for node_id, node in self.nodes.items() if node.is_up]

    def neighbors(self, node_id: str) -> list[str]:
        """Direct radio neighbours of a node (empty if the node is down)."""
        if node_id not in self.graph:
            return []
        return list(self.graph.neighbors(node_id))

    def link_loss(self, u: str, v: str) -> float:
        """Packet loss probability of link u-v; 1.0 if there is no such link."""
        if not self.graph.has_edge(u, v):
            return 1.0
        return float(self.graph[u][v]["loss"])

    def is_connected(self) -> bool:
        """True if every live node can reach every other live node (validator check)."""
        if self.graph.number_of_nodes() <= 1:
            return True
        return nx.is_connected(self.graph)

    def isolated_nodes(self) -> list[str]:
        """Live nodes with no neighbour at all (the other validator check)."""
        return [node_id for node_id in self.graph if self.graph.degree(node_id) == 0]

    # --- mutators: the configuration changes a controller may apply -------------

    def set_tx_power(self, node_id: str, tx_power_dbm: float) -> None:
        """Change a node's transmit power, within the bounds of the action menu (D3)."""
        if not TX_POWER_MIN_DBM <= tx_power_dbm <= TX_POWER_MAX_DBM:
            raise ValueError(
                f"tx power {tx_power_dbm} dBm outside allowed range "
                f"[{TX_POWER_MIN_DBM}, {TX_POWER_MAX_DBM}]"
            )
        self.node(node_id).tx_power_dbm = tx_power_dbm
        self.rebuild_links()

    def set_channel(self, node_id: str, channel: int) -> None:
        """Move one node to another channel. May isolate it -- that is the point."""
        if channel not in ALLOWED_CHANNELS:
            raise ValueError(f"channel {channel} not in {ALLOWED_CHANNELS}")
        self.node(node_id).channel = channel
        self.rebuild_links()

    def set_ogm_interval(self, node_id: str, interval_s: float) -> None:
        """Change how often a node broadcasts OGMs, within the bounds of the menu (D3).

        Shorter interval -> faster detection of a change, more control overhead. The
        link graph does not depend on it, so no rebuild is needed.
        """
        if not OGM_INTERVAL_MIN_S <= interval_s <= OGM_INTERVAL_MAX_S:
            raise ValueError(
                f"OGM interval {interval_s} s outside allowed range "
                f"[{OGM_INTERVAL_MIN_S}, {OGM_INTERVAL_MAX_S}]"
            )
        self.node(node_id).ogm_interval_s = interval_s

    def set_behaviour(
        self,
        node_id: str,
        behaviour: NodeBehaviour,
        *,
        drop_probability: float | None = None,
    ) -> None:
        """Make a node an attacker (scenarios only -- no controller may call this).

        A blackhole drops everything it forwards; a grayhole drops
        ``drop_probability`` of it (0.3-0.5 in the scenarios, C2).
        """
        node = self.node(node_id)
        node.behaviour = behaviour
        if behaviour is NodeBehaviour.BLACKHOLE:
            node.data_drop_probability = 1.0
        elif behaviour is NodeBehaviour.GRAYHOLE:
            if drop_probability is None:
                raise ValueError("a grayhole needs an explicit drop_probability")
            node.data_drop_probability = drop_probability
        else:
            node.data_drop_probability = 0.0

    def move_node(self, node_id: str, x: float, y: float) -> None:
        """Put a node at a new position (the mobility scenario S3 steps it along)."""
        node = self.node(node_id)
        node.x, node.y = x, y
        self.rebuild_links()

    def fail_node(self, node_id: str) -> None:
        """Turn a node off: it stops transmitting, so all its links disappear (S1)."""
        self.node(node_id).state = NodeState.DOWN
        self.rebuild_links()

    def revive_node(self, node_id: str) -> None:
        """Turn a node back on."""
        self.node(node_id).state = NodeState.UP
        self.rebuild_links()

    def add_interference_zone(self, zone: InterferenceZone) -> None:
        """Make an area noisy (S2)."""
        self.interference_zones.append(zone)
        self.rebuild_links()

    def clear_interference(self) -> None:
        """Remove all interference zones."""
        self.interference_zones.clear()
        self.rebuild_links()

    # --- digital twin support ---------------------------------------------------

    def copy(self) -> "MeshNetwork":
        """Independent deep copy, used by the validator's digital twin."""
        return copy.deepcopy(self)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"MeshNetwork(nodes={len(self.nodes)}, up={len(self.up_node_ids())}, "
            f"links={self.graph.number_of_edges()})"
        )


# --- topology factories ----------------------------------------------------------


def line_topology(
    spacing_m: float = DEFAULT_SPACING_M,
    *,
    base_loss: float = DEFAULT_BASE_LOSS,
) -> MeshNetwork:
    """The 4-node development topology: ``G - A - B - C`` in a straight line.

    At the default 20 dBm the range is 100 m, so with 80 m spacing each node reaches
    only its immediate neighbours (80 m < 100 m < 160 m) and the graph is a path.
    Chosen for Day 1 because killing A cuts B and C off from the gateway entirely,
    which makes the first PDR plot unambiguous.
    """
    nodes = [
        Node("G", 0.0, 0.0),
        Node("A", spacing_m, 0.0),
        Node("B", 2 * spacing_m, 0.0),
        Node("C", 3 * spacing_m, 0.0),
    ]
    return MeshNetwork(nodes, base_loss=base_loss, gateway_id="G")


def grid_topology(
    rows: int = 4,
    cols: int = 4,
    spacing_m: float = DEFAULT_SPACING_M,
    *,
    base_loss: float = DEFAULT_BASE_LOSS,
) -> MeshNetwork:
    """A ``rows x cols`` grid, the 16-node topology used for the results.

    With 80 m spacing and 100 m range, horizontal and vertical neighbours are linked
    but diagonals are not (80 * sqrt(2) = 113 m > 100 m), so every node has 2-4
    neighbours -- enough alternative paths for re-routing to be a real decision.
    Node ids are ``n{row}{col}``; the gateway is the top-left node ``n00``.
    """
    nodes = [
        Node(f"n{r}{c}", c * spacing_m, r * spacing_m)
        for r in range(rows)
        for c in range(cols)
    ]
    return MeshNetwork(nodes, base_loss=base_loss, gateway_id="n00")


#: Layout seed of the random topology used by the secondary runs. Fixed here, and
#: fixed *once*: the preregistration (§4) calls for "16-node random (fixed layout
#: seed)", and a layout that changed with the run seed would make the secondary runs a
#: comparison of topologies rather than of controllers.
RANDOM_LAYOUT_SEED = 2026

#: Side of the square the random topology is drawn in. **Not** the grid's 240 m: 16
#: nodes placed uniformly at random in 240 x 240 m have a mean degree of 6.6 against
#: the grid's 3.0, because random points are on average closer together than lattice
#: points. A mesh with twice the alternative paths is an easier mesh, so the secondary
#: runs would have compared density, not randomness. 340 m was chosen by measurement
#: (mean degree 3.38, the closest match that still yields a connected layout), and the
#: residual difference -- the random mesh has a leaf node where the grid's minimum
#: degree is 2 -- is reported rather than tuned away.
RANDOM_AREA_M = 340.0


def random_topology(
    node_count: int = 16,
    *,
    layout_seed: int = RANDOM_LAYOUT_SEED,
    area_m: float = RANDOM_AREA_M,
    base_loss: float = DEFAULT_BASE_LOSS,
    max_attempts: int = 500,
) -> MeshNetwork:
    """``node_count`` nodes placed uniformly at random in a square, resampled until
    the mesh is connected.

    Why resample rather than accept whatever comes out: a layout that is already split
    in two has no path from half the nodes to the gateway *before* any fault, so every
    run on it would start with a PDR of about one half and the fault would be
    invisible. Rejecting such layouts is a statement about which topologies the study
    covers (connected ones), and it is recorded here rather than hidden in a notebook.

    The gateway is the node closest to the origin, so it sits at a corner as it does in
    the grid; putting it in the middle would shorten every path and make the random
    topology easier rather than merely different. Node ids are ``r00``, ``r01``, ... in
    the order drawn, so they are stable for a given ``layout_seed``.
    """
    rng = random.Random(layout_seed)
    for attempt in range(max_attempts):
        nodes = [
            Node(f"r{index:02d}", rng.uniform(0.0, area_m), rng.uniform(0.0, area_m))
            for index in range(node_count)
        ]
        corner = min(nodes, key=lambda node: node.x**2 + node.y**2)
        network = MeshNetwork(nodes, base_loss=base_loss, gateway_id=corner.id)
        if network.is_connected() and not network.isolated_nodes():
            return network
    raise RuntimeError(
        f"no connected layout of {node_count} nodes in {area_m:.0f} m after "
        f"{max_attempts} attempts: the area is too large for the radio range"
    )
