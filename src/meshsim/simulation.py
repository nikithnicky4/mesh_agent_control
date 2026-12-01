"""The event loop: SimPy processes that drive network, protocol and traffic.

This module is the only place where *time* exists. It is not in the module list of
the original project plan -- the loop would otherwise have had to live inside
``protocol.py`` or ``traffic.py``, which would have made both untestable without an
event loop and would have forced the digital twin to copy protocol state and timing
together. One extra module keeps every other file pure.

Four kinds of process run concurrently:

* **OGM process**, one per node -- broadcasts an OGM every ``ogm_interval_s`` (B1).
* **Routing process** -- recomputes the routing table every ``route_update_interval_s``
  from the current TQ tables (B3). This is the "round" the paper refers to.
* **Traffic process**, one per source -- sends data packets to the gateway.
* **Event process** -- applies scheduled faults (node failure, interference, an
  attacker switching on) at their time. Scenarios S1-S7 are built out of these.

Simulated time is independent of wall-clock time, so a 300 s run takes a fraction of
a second. When the agents are added, the loop simply blocks while they think and no
simulated time passes (D1).
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

import simpy

from meshsim.metrics import DEFAULT_BUCKET_S, MetricsCollector
from meshsim.network import MeshNetwork
from meshsim.protocol import (
    DEFAULT_MIN_TQ,
    DEFAULT_TQ_WINDOW_S,
    RoutingTable,
    TQTable,
    compute_routes,
)
from meshsim.traffic import PER_HOP_DELAY_S, forward_packet


@dataclass
class SimConfig:
    """Everything about a run that is not the topology itself."""

    duration_s: float = 300.0
    #: No data is sent during warm-up: the TQ window needs a few seconds of OGMs
    #: before routes exist at all, and those first seconds are not a result.
    warmup_s: float = 10.0
    tq_window_s: float = DEFAULT_TQ_WINDOW_S
    route_update_interval_s: float = 1.0
    min_tq: float = DEFAULT_MIN_TQ
    data_rate_pps: float = 1.0
    per_hop_delay_s: float = PER_HOP_DELAY_S
    metrics_bucket_s: float = DEFAULT_BUCKET_S
    seed: int = 0
    #: Which nodes send data. None = every live node except the gateway;
    #: an empty sequence means no data plane at all (used by the digital twin).
    sources: Sequence[str] | None = None
    #: Simulated time the run starts at. Non-zero only for the digital twin, which
    #: continues a live run from the instant it was copied, so that the TQ window's
    #: absolute timestamps stay meaningful.
    start_time_s: float = 0.0


@dataclass
class ScheduledEvent:
    """A fault (or any change) applied to the network at a given simulated time.

    ``label`` is recorded so the run log says what the ground truth was, which is
    what a diagnosis is later scored against.
    """

    time_s: float
    action: Callable[[MeshNetwork], None]
    label: str = ""


@dataclass
class RunResult:
    """What a finished run produced."""

    metrics: MetricsCollector
    network: MeshNetwork
    routing: RoutingTable
    events_applied: list[tuple[float, str]] = field(default_factory=list)


class Simulation:
    """One run: a network, a schedule of faults, and the processes that drive them."""

    def __init__(
        self,
        network: MeshNetwork,
        config: SimConfig | None = None,
        events: Iterable[ScheduledEvent] = (),
    ) -> None:
        self.network = network
        self.config = config or SimConfig()
        self.events = sorted(events, key=lambda event: event.time_s)
        self.env = simpy.Environment(initial_time=self.config.start_time_s)
        # A single seeded RNG for every random draw in the run (OGM reception, link
        # loss, attacker drops, process jitter), so a run is reproducible from its seed.
        self.rng = random.Random(self.config.seed)
        self.tq_table = TQTable(window_s=self.config.tq_window_s)
        self.metrics = MetricsCollector()
        self.routing = RoutingTable(gateway=self._gateway_id())
        self.events_applied: list[tuple[float, str]] = []
        self._started = False
        #: Nodes no path may run *through* (see ``compute_routes``). A controller adds
        #: to this set by applying a ``blacklist_neighbor`` action; nothing else writes it.
        self.blacklist: set[str] = set()
        #: Per-node blacklists for the decentralised arm (amendment A11):
        #: ``{node: {neighbours it alone refuses to route through}}``. Empty for every
        #: centralised arm, and while it is empty ``compute_routes`` behaves exactly as
        #: before, so every committed result reproduces unchanged.
        self.local_blacklist: dict[str, set[str]] = {}

    # --- public API -----------------------------------------------------------

    def start(self) -> None:
        """Register the processes. Idempotent, so calling it twice is harmless."""
        if self._started:
            return
        self._started = True
        for node_id in self.network.node_ids():
            self.env.process(self._ogm_process(node_id))
        self.env.process(self._routing_process())
        for source in self._source_ids():
            self.env.process(self._traffic_process(source))
        if self.events:
            self.env.process(self._event_process())

    def advance_to(self, time_s: float) -> None:
        """Run forward to ``time_s`` of simulated time and stop there.

        Split out of :meth:`run` so that a run can be paused: the controller loop
        (D3) advances the simulation, stops, observes, decides, applies, and advances
        again. While it is stopped **no simulated time passes at all**, which is what
        makes the comparison between a rule baseline and an LLM agent fair -- the
        agent's seconds of thinking must not cost it packets (project plan D1).
        """
        self.start()
        if time_s > self.env.now:
            self.env.run(until=time_s)

    def result(self) -> RunResult:
        """The state of the run as it stands now."""
        return RunResult(
            metrics=self.metrics,
            network=self.network,
            routing=self.routing,
            events_applied=self.events_applied,
        )

    def run(self, until: float | None = None) -> RunResult:
        """Run until ``duration_s`` (or ``until``) of simulated time has passed."""
        self.advance_to(self.config.duration_s if until is None else until)
        return self.result()

    # --- processes ------------------------------------------------------------

    def _ogm_process(self, node_id: str):
        """Broadcast an OGM every interval, for as long as the node is alive.

        The random start offset is deliberate: without it every node would transmit
        at exactly t = 0, 1, 2 ... which is both unrealistic and would hide any
        effect of changing a single node's interval. batman-adv jitters for the
        same reason (to avoid synchronised broadcasts colliding).
        """
        node = self.network.node(node_id)
        yield self.env.timeout(self.rng.uniform(0.0, node.ogm_interval_s))
        while True:
            if node.is_up:
                self._broadcast_ogm(node_id)
            # Re-read the interval each time: a controller may have changed it.
            yield self.env.timeout(node.ogm_interval_s)

    def _routing_process(self):
        """Recompute every node's route to the gateway once per round (B3)."""
        while True:
            self._update_routes()
            yield self.env.timeout(self.config.route_update_interval_s)

    def _traffic_process(self, source: str):
        """Send data packets from one source to the gateway at a fixed rate."""
        interval = 1.0 / self.config.data_rate_pps
        yield self.env.timeout(self.config.warmup_s + self.rng.uniform(0.0, interval))
        while True:
            self._send_data_packet(source)
            yield self.env.timeout(interval)

    def _event_process(self):
        """Apply each scheduled fault at its time."""
        now = self.config.start_time_s
        for event in self.events:
            if event.time_s > now:
                yield self.env.timeout(event.time_s - now)
                now = event.time_s
            event.action(self.network)
            self.events_applied.append((now, event.label))

    # --- the work each process does -------------------------------------------

    def _broadcast_ogm(self, sender: str) -> None:
        """One broadcast: every neighbour receives it independently, or does not (A5)."""
        self.metrics.record_ogm()
        for receiver in self.network.neighbors(sender):
            if self.rng.random() >= self.network.link_loss(sender, receiver):
                self.tq_table.record_reception(receiver, sender, self.env.now)

    def _update_routes(self) -> None:
        self.routing = compute_routes(
            self.network,
            self.tq_table,
            self.env.now,
            gateway=self._gateway_id(),
            min_tq=self.config.min_tq,
            blacklist=self.blacklist,
            local_blacklist=self.local_blacklist,
        )

    def _send_data_packet(self, source: str) -> None:
        """Send one packet along the currently known route and record its fate.

        A source that is down sends nothing at all -- it is not recorded as a lost
        packet, because PDR is delivered/sent and a dead node sends nothing.
        """
        if not self.network.node(source).is_up:
            return
        gateway = self._gateway_id()
        outcome = forward_packet(
            self.network,
            self.routing.path_to_gateway(source),
            self.rng,
            source=source,
            destination=gateway,
            now=self.env.now,
            per_hop_delay_s=self.config.per_hop_delay_s,
        )
        self.metrics.record_packet(outcome)

    # --- helpers ---------------------------------------------------------------

    def _gateway_id(self) -> str:
        gateway = self.network.gateway_id
        if gateway is None:
            raise ValueError("the network needs a gateway_id to route traffic to")
        return gateway

    def _source_ids(self) -> list[str]:
        if self.config.sources is not None:
            return list(self.config.sources)
        gateway = self._gateway_id()
        return [node_id for node_id in self.network.node_ids() if node_id != gateway]
