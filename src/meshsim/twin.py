"""The digital twin: replay a plan on a copy of the mesh before applying it.

Box (4) of Fig. 1 asks two different questions about a plan, and only one of them can
be answered by looking at the configuration:

* *Is it structurally safe right now?* -- does the mesh stay connected, is any node
  isolated, is the control-traffic budget respected. Answerable from the changed
  configuration directly.
* *Is it still safe in twenty seconds?* -- not answerable statically, because the
  routing metric is a **sliding window**. Raising a node's OGM interval to 5 s does
  nothing at the instant it is applied; ten seconds later that node's TQ at its
  neighbours has thinned out, links can fall below the usable threshold, and a node
  that looked fine can end up with no route. The twin exists for that second question.

What the twin deliberately cannot see
-------------------------------------
**The twin runs with the data plane switched off** (``sources=()``: no data packets at
all). It therefore has no notion of delivery, and cannot tell a blackhole from an
honest relay -- it does not even look.

That restriction is the whole point. The twin is a deep copy of the simulator state,
as the project plan specifies, so it *could* be asked "what would PDR be if we
blacklisted n10?" and would answer correctly, because the copy contains the attacker's
real drop probability. Asking that would turn the safety layer into an oracle: the
validator would be diagnosing the attack, the agents would be redundant, and RQ1 and
RQ3 would be measuring the validator rather than the LLM. So the twin answers
**structural** questions only -- connectivity, isolation, who still has a route, how
much control traffic the plan costs -- all of which are properties of the
configuration and the routing metric, independent of what any node does with data.

Determinism: the twin is seeded from the run seed plus a fixed offset, like the probe
RNG, so validating a plan never consumes randomness from the live run (T6).
"""

from __future__ import annotations

import copy
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field

from meshsim.network import DEFAULT_OGM_INTERVAL_S, MeshNetwork
from meshsim.parameters import TWIN_REPLAY_S
from meshsim.protocol import DEFAULT_MIN_TQ, TQTable, compute_routes

#: Added to the run seed for the twin's RNG, so a replay cannot shift the live run's
#: random draws. Different from the probe offset for the same reason.
TWIN_SEED_OFFSET = 20_000

#: How often the replay inspects itself. The worst instant over the horizon is what
#: matters, not the state at the end: a plan that strands a node for five seconds and
#: then recovers is still a plan that stranded a node.
TWIN_SAMPLE_INTERVAL_S = 1.0


def overhead_factor(network: MeshNetwork) -> float:
    """Control-traffic rate as a multiple of the all-defaults rate.

    The sum of ``1 / ogm_interval`` over live nodes is the number of OGM broadcasts
    per second the configuration will produce; dividing by the same sum at the default
    interval makes the figure independent of node count and run length, which is what
    lets one budget serve the 9-, 16- and 25-node topologies unchanged.
    """
    live = [network.node(node_id) for node_id in network.up_node_ids()]
    if not live:
        return 0.0
    actual = sum(1.0 / node.ogm_interval_s for node in live)
    default = len(live) / DEFAULT_OGM_INTERVAL_S
    return actual / default


@dataclass
class TwinOutcome:
    """Structural facts observed over the whole replay horizon -- worst case, not final.

    Every field is the *worst* value seen at any sample instant, because a plan is
    unsafe if it is ever unsafe, not only if it is unsafe at the end.
    """

    horizon_s: float
    samples: int
    connected: bool = True
    isolated_nodes: list[str] = field(default_factory=list)
    nodes_without_route: list[str] = field(default_factory=list)
    #: Starts at 0.0, not 1.0: the field is the *maximum* over the sampled instants,
    #: and a floor of 1.0 would report a plan that halves the control traffic as if it
    #: left it unchanged. The budget check only reads the maximum, so no verdict
    #: changes -- but a logged number that is quietly wrong is worse than a loud one.
    overhead_factor: float = 0.0

    def merge_sample(
        self,
        *,
        connected: bool,
        isolated: Iterable[str],
        without_route: Iterable[str],
        overhead: float,
    ) -> None:
        self.samples += 1
        self.connected = self.connected and connected
        for node_id in isolated:
            if node_id not in self.isolated_nodes:
                self.isolated_nodes.append(node_id)
        for node_id in without_route:
            if node_id not in self.nodes_without_route:
                self.nodes_without_route.append(node_id)
        self.overhead_factor = max(self.overhead_factor, overhead)


def replay(
    network: MeshNetwork,
    tq_table: TQTable,
    *,
    now: float,
    seed: int,
    blacklist: Collection[str] = (),
    horizon_s: float = TWIN_REPLAY_S,
    min_tq: float = DEFAULT_MIN_TQ,
    sample_interval_s: float = TWIN_SAMPLE_INTERVAL_S,
) -> TwinOutcome:
    """Run a copy of the mesh forward ``horizon_s`` seconds and report what held.

    ``network`` and ``tq_table`` are copied, so the caller may pass live objects: the
    replay cannot touch them. The copy starts at simulated time ``now`` so the TQ
    window's absolute timestamps remain valid -- a twin that started at t = 0 with a
    window full of receptions timestamped t = 120 would compute nonsense.

    No scenario events are replayed. The twin therefore predicts "if conditions stay
    as they are", which is the honest prediction: a validator cannot know that a
    second node is about to fail.
    """
    # Imported here rather than at module scope: simulation.py imports from
    # protocol.py and metrics.py, and the twin is used *by* the validator, so a
    # top-level import would make the dependency direction harder to read.
    from meshsim.simulation import SimConfig, Simulation

    twin_network = copy.deepcopy(network)
    twin_tq = copy.deepcopy(tq_table)
    config = SimConfig(
        duration_s=now + horizon_s,
        warmup_s=0.0,
        min_tq=min_tq,
        seed=seed + TWIN_SEED_OFFSET,
        sources=(),  # no data plane: the twin cannot see delivery, by design
        start_time_s=now,
        tq_window_s=twin_tq.window_s,
    )
    twin = Simulation(twin_network, config)
    twin.tq_table = twin_tq
    twin.blacklist = set(blacklist)

    outcome = TwinOutcome(horizon_s=horizon_s, samples=0)
    gateway = twin_network.gateway_id
    sample_time = now
    while sample_time <= now + horizon_s:
        twin.advance_to(sample_time)
        routing = compute_routes(
            twin_network,
            twin_tq,
            sample_time,
            gateway=gateway,
            min_tq=min_tq,
            blacklist=twin.blacklist,
        )
        reachable = set(routing.reachable_nodes())
        # Same convergence caveat as in the validator: at a sample instant where
        # routing knows nothing at all (an empty TQ table, i.e. the very start of a
        # run), "every node is stranded" is an artefact of the warm-up and not a
        # property of the plan.
        converged = len(reachable) > 1
        outcome.merge_sample(
            connected=twin_network.is_connected(),
            isolated=twin_network.isolated_nodes(),
            without_route=[
                node_id
                for node_id in twin_network.up_node_ids()
                if node_id not in reachable
            ]
            if converged
            else [],
            overhead=overhead_factor(twin_network),
        )
        sample_time += sample_interval_s
    return outcome
