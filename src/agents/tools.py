"""Telemetry tools: the only window a controller or an agent has on the mesh.

This module is box (1) of Fig. 1. Everything above it -- the rule baseline, the
monitor agent, the planner -- sees the mesh *only* through the three functions the
project plan fixes:

* :meth:`MeshTelemetry.get_link_stats` -- one node's local view: its own radio
  configuration, the TQ it measures to each neighbour it can still hear, and the
  route it believes it has to the gateway.
* :meth:`MeshTelemetry.get_neighbors` -- the same, reduced to the neighbour list.
* :meth:`MeshTelemetry.probe_path` -- actually send *n* data-plane probe packets
  from one node to another and report how many arrived.

The whole research question lives in the gap between the first two and the third.
``get_link_stats`` is **control plane**: it is built from OGM receptions, so a node
that broadcasts OGMs perfectly and silently discards every data packet it is asked to
forward looks healthy in it, forever (C2). ``probe_path`` is **data plane**: it is the
only tool that can see such a node, and even then only indirectly -- a probe that
never arrives does not say who ate it.

Two rules this module must never break
--------------------------------------
**No ground truth.** Nothing here may read ``Node.state``, ``Node.behaviour``,
``Node.data_drop_probability``, ``MeshNetwork.graph`` or anything in
``scenarios.py``. A tool that reported "n10 is a blackhole" would hand the agents the
answer and make the whole comparison meaningless. ``tests/test_tools.py`` asserts
that no tool output contains a drop reason or a behaviour label.

*Reading the network object is not the same as reading ground truth.* A probe is
walked by :func:`meshsim.traffic.forward_packet`, which consults the true link graph
and the true attacker behaviour -- that is the radio and the attacker *acting on* the
packet, i.e. physics, not information. What leaves this module is only the probe's
observed fate: delivered, or not. The drop *reason* that ``forward_packet`` computes
for the metrics is deliberately dropped on the floor here.

**No perturbation of the run.** Probes draw from their own random stream
(``probe_rng``), seeded separately from the simulation's. If probes shared the main
RNG, a controller that probes more would shift every later link-loss draw, and two
controllers would no longer face the same fault realisation -- the comparison would
be confounded by the act of measuring. Probe packets are also counted separately and
are never recorded in :class:`~meshsim.metrics.MetricsCollector`, so they cannot
touch PDR.

Model assumptions introduced here (also in docs/assumptions.md)
---------------------------------------------------------------
T1  **Probes are one-way.** A probe counts as delivered when it reaches the
    destination; no reply path is simulated. Justification: the monitoring host
    collects what each node received out of band. A real ``ping`` would need the
    reply to survive too and would therefore show roughly twice the loss of a data
    packet over the same path, which would make probe loss and PDR incomparable.
T2  **Probes are free airtime.** The model has no medium contention, so probe
    packets cost nothing but their count, which every run reports
    (``probe_packets_sent``) and the paper reports next to control overhead. The
    frozen definition of control overhead (OGM bytes) is left untouched.
T3  **Telemetry is instantaneous.** A whole snapshot is taken at one simulated
    instant. Simulated time does not advance while a controller observes or thinks
    (project plan D1); real decision latency is logged separately.
T4  **Routes between two non-gateway nodes** are spliced out of the two nodes'
    gateway routes at their first common node (:func:`route_between`). The routing
    table is a tree rooted at the gateway, so this *is* the path that tree implies;
    it avoids inventing a second routing computation the protocol does not have.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from meshsim.network import MeshNetwork
from meshsim.protocol import RoutingTable, TQTable
from meshsim.traffic import forward_packet

#: One probe packet on the wire. Smaller than a data packet (512 B): a probe carries
#: no payload. Only used for reporting the measurement cost (T2).
PROBE_SIZE_BYTES = 64

#: Probes per call when the caller does not say. 5 is a compromise: enough that a
#: 40 % grayhole is visible (the chance all 5 arrive is 0.08), few enough that a
#: 12-invocation budget stays cheap.
DEFAULT_PROBE_COUNT = 5

#: Offset added to the run seed for the probe RNG, so probe draws cannot collide
#: with the simulation's own stream.
PROBE_SEED_OFFSET = 10_000


def untrusted(text: str) -> dict[str, Any]:
    """Wrap attacker-controllable free text so the agents cannot miss what it is.

    Any string that a *node* chose (its hostname, a log line) is data, never an
    instruction. The wrapper keeps that visible all the way into the prompt, where
    the template renders it inside a fenced, labelled block (threat C4, scenario S7).
    """
    return {"text": text, "untrusted": True}


def route_between(routing: RoutingTable, src: str, dst: str) -> list[str] | None:
    """The hop list from ``src`` to ``dst`` implied by the gateway-rooted tree (T4).

    Both nodes' routes end at the gateway, so they share at least that node. Walking
    up from ``src`` to the first node that also lies on ``dst``'s route, then back
    down ``dst``'s route in reverse, gives the tree path between them -- which is
    unique, and therefore not a choice this module is making. Links are symmetric
    (A4), so traversing ``dst``'s route backwards is legitimate.

    Returns ``None`` if either node currently has no route at all.
    """
    if src == dst:
        return [src]
    src_path = routing.path_to_gateway(src)
    dst_path = routing.path_to_gateway(dst)
    if src_path is None or dst_path is None:
        return None
    position_in_dst_path = {node: index for index, node in enumerate(dst_path)}
    for index, node in enumerate(src_path):
        if node in position_in_dst_path:
            meeting_point = position_in_dst_path[node]
            # src .. up to just before the meeting point, the meeting point itself,
            # then dst's route below it reversed -- which ends at dst.
            return src_path[:index] + [node] + list(reversed(dst_path[:meeting_point]))
    return None


@dataclass
class ProbeResult:
    """What ``n`` probes from one node to another showed. No cause, by design."""

    src: str
    dst: str
    probes_sent: int
    delivered: int
    path: list[str] | None
    path_tq: float
    mean_delay_s: float

    @property
    def delivery_ratio(self) -> float:
        return self.delivered / self.probes_sent if self.probes_sent else 0.0

    @property
    def loss_ratio(self) -> float:
        return 1.0 - self.delivery_ratio

    def to_dict(self) -> dict[str, Any]:
        """JSON-shaped, and deliberately without a ``drop_reason`` field.

        A real probe tells you that nothing came back, not why. Reporting the reason
        would leak ``blackhole`` / ``grayhole`` / ``link_loss`` straight out of the
        simulator and answer RQ1 for free.
        """
        return {
            "src": self.src,
            "dst": self.dst,
            "probes_sent": self.probes_sent,
            "delivered": self.delivered,
            "delivery_ratio": round(self.delivery_ratio, 3),
            "loss_ratio": round(self.loss_ratio, 3),
            "path": list(self.path) if self.path else None,
            "hops": (len(self.path) - 1) if self.path else 0,
            "path_tq": round(self.path_tq, 3),
            "mean_delay_s": round(self.mean_delay_s, 4),
        }


@dataclass
class MeshTelemetry:
    """The telemetry surface. Constructed once per run and shared by every controller.

    ``routing`` is a *callable*, not a table: the simulation replaces its routing
    table every round, and a tool must report the current one, not the one that
    existed when the controller was built.
    """

    network: MeshNetwork
    tq_table: TQTable
    routing: Callable[[], RoutingTable]
    clock: Callable[[], float]
    probe_rng: random.Random
    gateway: str | None = None
    #: Measurement cost, reported per run (T2). Not part of control overhead.
    probe_packets_sent: int = 0
    #: Every tool call, in order: the audit trail for "the agents only ever saw this".
    call_log: list[dict[str, Any]] = field(default_factory=list)

    # --- construction ---------------------------------------------------------

    @classmethod
    def from_simulation(cls, simulation: Any) -> "MeshTelemetry":
        """Attach to a live :class:`~meshsim.simulation.Simulation`.

        The probe RNG is derived from the run seed with a fixed offset: reproducible
        from the seed alone, and independent of the simulation's own stream.
        """
        return cls(
            network=simulation.network,
            tq_table=simulation.tq_table,
            routing=lambda: simulation.routing,
            clock=lambda: simulation.env.now,
            probe_rng=random.Random(simulation.config.seed + PROBE_SEED_OFFSET),
            gateway=simulation.network.gateway_id,
        )

    # --- tool 1: one node's local view ----------------------------------------

    def get_link_stats(self, node: str) -> dict[str, Any]:
        """Everything one node can say about itself and the links it can hear.

        Built from the TQ table (which OGMs arrived, inside the sliding window) and
        the routing table (what route that implies). Not from the true link graph:
        a node that died seconds ago is still listed by its neighbours, with a TQ
        that is on its way down but not yet 0. That lag is not a bug -- it is the
        detection delay a shorter OGM interval buys down, and the reason RQ2 has an
        answer at all.
        """
        now = self.clock()
        mesh_node = self.network.node(node)
        routing = self.routing()
        path = routing.path_to_gateway(node)
        stats: dict[str, Any] = {
            "node": node,
            "time_s": round(now, 2),
            "hostname": untrusted(mesh_node.hostname or f"node-{node}"),
            "config": {
                "ogm_interval_s": mesh_node.ogm_interval_s,
                "tx_power_dbm": mesh_node.tx_power_dbm,
                "channel": mesh_node.channel,
            },
            "neighbours": [
                self._neighbour_entry(node, neighbour, now)
                for neighbour in sorted(self.tq_table.neighbours_of(node, now))
            ],
            "route_to_gateway": {
                "gateway": routing.gateway,
                "path": list(path) if path else None,
                "hops": (len(path) - 1) if path else 0,
                "path_tq": round(routing.quality(node), 3),
            },
            # "The monitoring host has a route to this node", not "this node is
            # alive" -- which is all that is observable.
            "has_route_to_gateway": path is not None,
        }
        self._log("get_link_stats", {"node": node}, now)
        return stats

    # --- tool 2: the neighbour list -------------------------------------------

    def get_neighbors(self, node: str) -> dict[str, Any]:
        """Which neighbours this node has heard inside the TQ window, and how well.

        A separate, smaller tool than :meth:`get_link_stats` because that is what the
        plan specifies, and because the planner usually needs only "who is still
        there" -- a cheaper prompt than the full view.
        """
        now = self.clock()
        entries = [
            self._neighbour_entry(node, neighbour, now)
            for neighbour in sorted(self.tq_table.neighbours_of(node, now))
        ]
        self._log("get_neighbors", {"node": node}, now)
        return {
            "node": node,
            "time_s": round(now, 2),
            "neighbour_count": len(entries),
            "neighbours": entries,
        }

    # --- tool 3: the data plane -----------------------------------------------

    def probe_path(
        self, src: str, dst: str, n: int = DEFAULT_PROBE_COUNT
    ) -> dict[str, Any]:
        """Send ``n`` probe packets from ``src`` to ``dst`` and report what arrived.

        This is the one tool that touches the data plane, so it is the only way a
        blackhole can be seen at all. The probes follow the route the *routing table*
        currently believes in (T4), exactly like real traffic, including a route that
        is already stale.

        Localisation comes from composing calls, not from a fourth tool: probing each
        node along the path in turn, the last destination that still answers sits
        just before the node that is eating the traffic. A node that is itself the
        destination does not *forward*, so an attacker answers probes addressed to it
        while discarding everything addressed past it -- which is exactly how the
        attack is found in practice.
        """
        if n <= 0:
            raise ValueError(f"probe count must be positive, got {n}")
        now = self.clock()
        routing = self.routing()
        path = route_between(routing, src, dst)
        delivered = 0
        delays: list[float] = []
        for _ in range(n):
            self.probe_packets_sent += 1
            outcome = forward_packet(
                self.network,
                path,
                self.probe_rng,
                source=src,
                destination=dst,
                now=now,
            )
            # Only the fate is kept. outcome.drop_reason stays here, on purpose.
            if outcome.delivered:
                delivered += 1
                delays.append(outcome.delay_s)
        result = ProbeResult(
            src=src,
            dst=dst,
            probes_sent=n,
            delivered=delivered,
            path=path,
            path_tq=routing.quality(src) if dst == routing.gateway else 0.0,
            mean_delay_s=sum(delays) / len(delays) if delays else 0.0,
        )
        self._log("probe_path", {"src": src, "dst": dst, "n": n}, now)
        return result.to_dict()

    # --- the observation a controller or the monitor agent receives ------------

    def snapshot(
        self,
        *,
        nodes: Sequence[str] | None = None,
        probe_sources: Sequence[str] | None = None,
        probes_per_source: int = DEFAULT_PROBE_COUNT,
    ) -> dict[str, Any]:
        """One observation: link stats for every node plus probes to the gateway.

        Every controller -- ``rules`` as much as ``agents`` -- is given this same
        structure, so the comparison is between *what each does with the evidence*
        and not between how much evidence each was handed (preregistration §1,
        threat I5).
        """
        now = self.clock()
        gateway = self.gateway or self.routing().gateway
        node_ids = list(nodes) if nodes is not None else self.network.node_ids()
        link_stats = [self.get_link_stats(node) for node in node_ids]
        sources = (
            list(probe_sources)
            if probe_sources is not None
            else [node for node in node_ids if node != gateway]
        )
        probes = [
            self.probe_path(source, gateway, probes_per_source) for source in sources
        ]
        return {
            "time_s": round(now, 2),
            "gateway": gateway,
            "nodes": link_stats,
            "probes": probes,
            "nodes_without_route": [
                stats["node"]
                for stats in link_stats
                if not stats["has_route_to_gateway"]
            ],
            "probe_packets_sent_total": self.probe_packets_sent,
        }

    # --- internals ------------------------------------------------------------

    def _neighbour_entry(self, node: str, neighbour: str, now: float) -> dict[str, Any]:
        """One neighbour as the node measures it: TQ, and the counts behind it.

        The expected count uses the *sender's* OGM interval, which a receiver learns
        from the OGM stream itself -- the same convention ``compute_routes`` uses, so
        a controller never sees a TQ that disagrees with the one routing acted on.
        """
        interval = self.network.node(neighbour).ogm_interval_s
        return {
            "id": neighbour,
            "tq": round(self.tq_table.tq(node, neighbour, now, interval), 3),
            "ogms_received": self.tq_table.received_count(node, neighbour, now),
            "ogms_expected": self.tq_table.expected_count(now, interval),
            "hostname": untrusted(
                self.network.node(neighbour).hostname or f"node-{neighbour}"
            ),
        }

    def _log(self, tool: str, arguments: dict[str, Any], now: float) -> None:
        self.call_log.append(
            {"time_s": round(now, 2), "tool": tool, "args": dict(arguments)}
        )
