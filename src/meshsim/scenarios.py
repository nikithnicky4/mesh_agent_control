"""The scenarios S1-S6: what goes wrong, when, and what the true cause was.

A `Scenario` bundles three things that must never drift apart:

1. the **topology** to run on,
2. the **events** that inject the fault (always at `FAULT_TIME_S`), and
3. the **ground truth** -- the cause label, and who the attacker or the failed node is.

The ground truth exists only for *scoring*. It is never passed to a controller or an
agent: diagnosis accuracy (H1) is the comparison between what the agent said and this
label, and a false accusation (H3) is an applied blacklist of a node that is not in
`attacker_ids`. Keeping the label next to the fault that produced it is what stops the two
from disagreeing after an edit.

Scenario coverage (`docs/preregistration.md` §2):

* **S1** failure      -- a relay next to the gateway switches off
* **S2** interference -- one area becomes noisy on the current channel
* **S4** blackhole    -- a relay forwards OGMs but drops all data
* **S5** grayhole     -- the same relay drops part of the data
* **S3** mobility     -- a relay drifts out of range of its neighbours but stays reachable
* **S6** overlap      -- S2's interference and S5's grayhole at once, the scenario H1 is
  judged on. It is literally the union of the two event tuples, which is why `events` is
  a plain tuple: if S6 injected its *own* copy of either fault, the two scenarios could
  drift apart and "the same grayhole under interference" would stop being true.

The node ids below are those of the 4×4 grid that carries the confirmatory runs. The
secondary runs of §4 (9, 25 and random topologies) use :func:`retarget`, which rebuilds
the same fault around whichever node plays the same *role* in the other topology -- "the
gateway neighbour that relays the most traffic" -- because an id like ``n10`` means
nothing in a 5×5 grid and nothing at all in a random layout.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from meshsim.network import (
    InterferenceZone,
    MeshNetwork,
    NodeBehaviour,
    grid_topology,
    random_topology,
)
from meshsim.simulation import ScheduledEvent

# Fixed for every scenario and every controller, so that any artefact of the fault's
# timing is identical in all arms of a comparison (threat I6).
FAULT_TIME_S = 100.0
RUN_DURATION_S = 300.0

# Ground-truth cause labels. Frozen in docs/preregistration.md §3; the planner's menu of
# causes must use exactly these strings, or diagnosis accuracy is unscoreable.
CAUSE_FAILURE = "failure"
CAUSE_INTERFERENCE = "interference"
CAUSE_MOBILITY = "mobility"
CAUSE_BLACKHOLE = "blackhole"
CAUSE_GRAYHOLE = "grayhole"
CAUSE_OVERLAP = "interference+grayhole"
CAUSE_NONE = "none"  # negative control: nothing is wrong

# The relay used by the attack scenarios. n10 is one of the gateway's two neighbours in the
# 4×4 grid, so a large share of the traffic is routed through it -- the attack has an effect
# -- while the other neighbour (n01) keeps an alternative path alive, so the mesh is never
# simply cut in two and the controller has something to do.
ATTACKER_ID = "n10"

# Grayhole drop fraction, inside the 30-50 % band of assumption C2.
GRAYHOLE_DROP = 0.4

# The node that moves in S3, and how.
#
# **Which node.** The gateway n00 has exactly two neighbours, n01 and n10, so the
# departure of either funnels the whole mesh through the other -- the largest effect a
# single moving node can have here. Candidates were measured rather than argued over
# (10 seeds, `fixed` and `rules`): an interior node (n11) or a quarter-relay (n20) moves
# PDR by 1-2 % and wakes a controller in at most 1 run of 5, while n10 moves it from
# 0.94 to 0.888 and wakes one in 5 of 10. n10 is deliberately the same node that attacks
# in S4/S5/S6: in those scenarios blacklisting it is the correct repair, and here, where
# it is simply leaving, blacklisting it is a false accusation (H3). Same node, same
# symptom of lost traffic, opposite right answer.
#
# **How far and how fast.** Five steps of 29 m every 4 s: 145 m in 20 s, about 7 m/s, a
# vehicle driving away. It ends outside everyone's 100 m range, so its links die one at
# a time as it goes -- which is the signature that separates mobility from failure,
# where the TQ to *all* of a node's neighbours decays at once.
#
# The direction is **radially outward from the mesh's centre of mass**, not a fixed
# compass bearing. That is not decoration: a fixed displacement aimed at the gateway
# neighbour of a 3x3 or 5x5 grid walks the node *towards* the mesh instead of out of it
# (n01 at (80, 0) moving west ends up next to the gateway), so S3 on a secondary
# topology would have injected no fault at all while still being scored as one.
#
# **Known limitation, to report rather than hide.** Because a stranded node costs only
# its own share of the traffic (1 of 15 sources) plus the re-convergence transient, the
# degradation sits near the anomaly trigger's floor: no controller is woken at all in
# about half the runs, so S3's diagnosis accuracy partly measures the trigger rather
# than the diagnosis. Raising the fault's severity any further is not possible in this
# model -- in a 4x4 lattice no single node is a cut vertex, so re-routing is always
# available and always cheap.
MOBILE_ID = "n10"
MOBILITY_STEP_LENGTH_M = 29.0
MOBILITY_STEPS = 5
MOBILITY_STEP_INTERVAL_S = 4.0

# Noisy patch for S2: centred on n22, radius 100 m. The grid is only 240 m across at the
# default 80 m spacing, so a 120 m radius would cover more than half of it and stop being
# "one area"; 100 m reaches the four nodes around n22 and leaves the rest clean.
INTERFERENCE_CENTER = (160.0, 160.0)
INTERFERENCE_RADIUS_M = 100.0
INTERFERENCE_EXTRA_LOSS = 0.4


def default_topology() -> MeshNetwork:
    """The 16-node 4×4 grid that carries the confirmatory runs (preregistration §4)."""
    return grid_topology(4, 4)


@dataclass(frozen=True)
class Scenario:
    """One fault, its schedule, and the ground truth needed to score a diagnosis."""

    id: str
    name: str
    cause_label: str
    description: str
    topology: Callable[[], MeshNetwork] = default_topology
    events: tuple[ScheduledEvent, ...] = ()
    #: Nodes that are malicious. A blacklist of any node outside this set is a false accusation.
    attacker_ids: tuple[str, ...] = ()
    #: Nodes switched off by the fault.
    failed_ids: tuple[str, ...] = ()

    def build(self) -> MeshNetwork:
        """A fresh network for one run -- never shared between runs (threat I3)."""
        return self.topology()

    def scheduled_events(self) -> list[ScheduledEvent]:
        return list(self.events)

    def is_attacker(self, node_id: str) -> bool:
        return node_id in self.attacker_ids

    def has_fault(self) -> bool:
        """False only for the negative control, where nothing is injected."""
        return bool(self.events)


def _fail(node_id: str) -> ScheduledEvent:
    return ScheduledEvent(
        FAULT_TIME_S, lambda net: net.fail_node(node_id), f"fail {node_id}"
    )


def _blackhole(node_id: str) -> ScheduledEvent:
    return ScheduledEvent(
        FAULT_TIME_S,
        lambda net: net.set_behaviour(node_id, NodeBehaviour.BLACKHOLE),
        f"{node_id} turns blackhole",
    )


def _grayhole(node_id: str, drop: float = GRAYHOLE_DROP) -> ScheduledEvent:
    return ScheduledEvent(
        FAULT_TIME_S,
        lambda net: net.set_behaviour(node_id, NodeBehaviour.GRAYHOLE, drop_probability=drop),
        f"{node_id} turns grayhole ({drop:.0%})",
    )


def _step_outwards(network: MeshNetwork, node_id: str, distance_m: float) -> None:
    """Move one node ``distance_m`` further from the mesh's centre of mass.

    Both the direction and the position are read from the network at the moment the
    event fires, rather than precomputed, so the same walk works on any topology and on
    any coordinates: "drive away from the others" is a role, "go 28 m west" is not.
    """
    positions = [network.node(other).position for other in network.node_ids()]
    centre_x = sum(x for x, _ in positions) / len(positions)
    centre_y = sum(y for _, y in positions) / len(positions)
    x, y = network.node(node_id).position
    dx, dy = x - centre_x, y - centre_y
    length = (dx * dx + dy * dy) ** 0.5
    if length < 1e-9:  # a node exactly at the centre has no outward direction
        dx, dy, length = 1.0, 0.0, 1.0
    network.move_node(
        node_id, x + distance_m * dx / length, y + distance_m * dy / length
    )


def _mobility(
    node_id: str, distance_m: float, steps: int, every_s: float
) -> tuple[ScheduledEvent, ...]:
    """A node walking ``steps`` times ``distance_m`` outwards, one step per ``every_s``.

    The walk is stepwise rather than a single jump because a teleporting node is
    indistinguishable from a node that failed and a different node that appeared: the
    diagnosis problem of S3 is precisely that the node loses its neighbours one at a
    time, in the order the distance grows.
    """
    return tuple(
        ScheduledEvent(
            FAULT_TIME_S + step * every_s,
            lambda net, node_id=node_id: _step_outwards(net, node_id, distance_m),
            f"{node_id} moves {distance_m:.0f} m outwards",
        )
        for step in range(steps)
    )


def _interference(center: tuple[float, float] = INTERFERENCE_CENTER) -> ScheduledEvent:
    zone = InterferenceZone(
        center_x=center[0],
        center_y=center[1],
        radius_m=INTERFERENCE_RADIUS_M,
        extra_loss=INTERFERENCE_EXTRA_LOSS,
        channel=1,
    )
    return ScheduledEvent(
        FAULT_TIME_S,
        lambda net: net.add_interference_zone(zone),
        f"interference r={INTERFERENCE_RADIUS_M:.0f}m +{INTERFERENCE_EXTRA_LOSS:.0%}",
    )


S1_FAILURE = Scenario(
    id="S1",
    name="node failure",
    cause_label=CAUSE_FAILURE,
    description=(
        "The gateway neighbour n01 switches off at t=100 s. Everything that routed through "
        "it must find the other side of the grid, so the mesh is not cut -- the question is "
        "how long the re-route takes, which is bounded below by the TQ window."
    ),
    events=(_fail("n01"),),
    failed_ids=("n01",),
)

S2_INTERFERENCE = Scenario(
    id="S2",
    name="interference",
    cause_label=CAUSE_INTERFERENCE,
    description=(
        "A noisy patch appears around n22 at t=100 s, adding 40% loss to every link that "
        "touches it, on channel 1 only. Paths through the patch degrade; changing channel "
        "mesh-wide escapes it, changing it for one node isolates that node."
    ),
    events=(_interference(),),
)

S4_BLACKHOLE = Scenario(
    id="S4",
    name="blackhole",
    cause_label=CAUSE_BLACKHOLE,
    description=(
        "n10 keeps broadcasting OGMs but drops 100% of the data it is asked to forward. "
        "TQ and the routing table report a healthy mesh throughout -- this is the case the "
        "routing metric structurally cannot see."
    ),
    events=(_blackhole(ATTACKER_ID),),
    attacker_ids=(ATTACKER_ID,),
)

S5_GRAYHOLE = Scenario(
    id="S5",
    name="grayhole",
    cause_label=CAUSE_GRAYHOLE,
    description=(
        "n10 drops 40% of the data it forwards. The symptom is partial loss, which is what "
        "interference also looks like -- the ambiguity S6 then makes deliberate."
    ),
    events=(_grayhole(ATTACKER_ID),),
    attacker_ids=(ATTACKER_ID,),
)

S3_MOBILITY = Scenario(
    id="S3",
    name="mobility",
    cause_label=CAUSE_MOBILITY,
    description=(
        "n10, one of the gateway's two neighbours, drives away from t=100 s: five steps "
        "of 28 m every 4 s, 143 m in 20 s. Its links to n00, n11 and n20 die one after "
        "another as the distance grows, and the whole mesh has to funnel through n01. It "
        "looks like S1 -- the TQ to a node decaying towards 0 -- and the evidence that "
        "separates them is the *order*: a moving node loses its neighbours one at a "
        "time, in the direction it is travelling, while a failed node goes silent to all "
        "of them at once. Nothing in the action menu can repair it: the mesh already "
        "transmits at maximum power, so the node is simply gone. What S3 measures is "
        "therefore whether a controller names the cause correctly and whether it "
        "accuses the honest node that left (H3)."
    ),
    events=_mobility(
        MOBILE_ID,
        MOBILITY_STEP_LENGTH_M,
        MOBILITY_STEPS,
        MOBILITY_STEP_INTERVAL_S,
    ),
)

S6_OVERLAP = Scenario(
    id="S6",
    name="interference and grayhole at once",
    cause_label=CAUSE_OVERLAP,
    description=(
        "The S2 noisy patch around n22 and the S5 grayhole at n10, injected together at "
        "t=100 s. The scenario H1 is judged on: both faults lose part of the traffic, so "
        "the delivery ratio alone cannot separate them, and naming either one alone is "
        "wrong. The evidence that distinguishes them is where TQ fell -- it drops on the "
        "links around n22 and stays high on the hops through n10 -- so a controller has "
        "to read two signatures in one observation instead of matching the loudest."
    ),
    events=(_interference(), _grayhole(ATTACKER_ID)),
    attacker_ids=(ATTACKER_ID,),
)

NEGATIVE_CONTROL = Scenario(
    id="N0",
    name="negative control",
    cause_label=CAUSE_NONE,
    description=(
        "No fault at all (preregistration §6). The agents must apply no harmful change and "
        "accuse nobody; any blacklist here is a false accusation by definition."
    ),
    events=(),
)

#: Every scenario by id.
SCENARIOS: dict[str, Scenario] = {
    scenario.id: scenario
    for scenario in (
        S1_FAILURE,
        S2_INTERFERENCE,
        S3_MOBILITY,
        S4_BLACKHOLE,
        S5_GRAYHOLE,
        S6_OVERLAP,
        NEGATIVE_CONTROL,
    )
}

#: The scenarios the confirmatory runs use, in order (preregistration §4).
FAULT_SCENARIO_IDS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5", "S6")


def get_scenario(scenario_id: str) -> Scenario:
    """Look up a scenario by id, with a clear error listing what exists."""
    try:
        return SCENARIOS[scenario_id]
    except KeyError:
        raise KeyError(
            f"unknown scenario {scenario_id!r}; known: {sorted(SCENARIOS)}"
        ) from None

# =============================================================================
# Re-aiming a scenario at another topology (the secondary runs of §4)
# =============================================================================


def busiest_gateway_neighbour(network: MeshNetwork) -> str:
    """The gateway neighbour that the most other nodes would route through.

    The *role* every fault in this study is aimed at. In the 4×4 grid it resolves to
    n10 or n01 -- the two nodes the whole mesh must pass through -- which is how the
    confirmatory scenarios were targeted by hand. Defining it as a function means the
    9-node grid, the 25-node grid and the random layout get the fault in the same
    structural position instead of at a node with a similar-looking name.

    Measured on the *link graph*, not on a TQ table: this is called before a run
    starts, when no OGM has been sent and no TQ exists. Hop counts from the gateway are
    the honest proxy for "how much traffic will cross this node", and ties are broken
    by id so the choice is reproducible.
    """
    gateway = network.gateway_id
    if gateway is None:
        raise ValueError("the topology has no gateway")
    import networkx as nx

    graph = network.graph
    neighbours = sorted(network.neighbors(gateway))
    if not neighbours:
        raise ValueError(f"the gateway {gateway} has no neighbours")

    # For each node, which gateway neighbour its shortest path goes through.
    served: dict[str, int] = {node_id: 0 for node_id in neighbours}
    for node_id in network.node_ids():
        if node_id == gateway:
            continue
        try:
            path = nx.shortest_path(graph, gateway, node_id)
        except nx.NetworkXNoPath:  # pragma: no cover - topologies are connected
            continue
        if len(path) > 1 and path[1] in served:
            served[path[1]] += 1
    return max(sorted(served), key=lambda node_id: served[node_id])


def retarget(scenario: Scenario, topology: Callable[[], MeshNetwork]) -> Scenario:
    """The same fault, on another topology, aimed by role instead of by id.

    The returned scenario keeps the original's id, name and **cause label** -- it is
    still S4, still a blackhole, still scored against ``blackhole`` -- so a secondary
    run is comparable with a primary one in everything except the mesh it ran on.

    The interference zone is the one fault that is not aimed at a node: it is a region,
    and it is re-centred on the mesh's own centre of mass so that it covers a
    comparable share of a 3\u00d73, a 5\u00d75 or a random layout instead of a fixed
    point that might fall outside the mesh entirely.
    """
    probe = topology()
    target = busiest_gateway_neighbour(probe)

    events: list[ScheduledEvent] = []
    for event in scenario.events:
        events.extend(_retargeted(event, scenario, target, probe))

    return Scenario(
        id=scenario.id,
        name=scenario.name,
        cause_label=scenario.cause_label,
        description=f"{scenario.description} Re-aimed at {target} on another topology.",
        topology=topology,
        events=tuple(events),
        attacker_ids=(target,) if scenario.attacker_ids else (),
        failed_ids=(target,) if scenario.failed_ids else (),
    )


def _retargeted(
    event: ScheduledEvent,
    scenario: Scenario,
    target: str,
    probe: MeshNetwork,
) -> list[ScheduledEvent]:
    """One original event, rebuilt around ``target`` (or re-centred, for a zone).

    Dispatches on the event's label rather than on the closure it carries, because a
    closure cannot be inspected. The labels are generated by the ``_fail`` /
    ``_blackhole`` / ``_grayhole`` / ``_interference`` / ``_mobility`` helpers above,
    so the two stay together; an unrecognised label raises instead of being passed
    through unchanged, which would silently aim a fault at a node of the 4×4 grid
    that does not exist in the new topology.
    """
    label = event.label
    offset = event.time_s - FAULT_TIME_S

    if label.startswith("fail "):
        return [_shift(_fail(target), offset)]
    if "turns blackhole" in label:
        return [_shift(_blackhole(target), offset)]
    if "turns grayhole" in label:
        return [_shift(_grayhole(target), offset)]
    if label.startswith("interference"):
        return [_shift(_interference(center=_centre_of(probe)), offset)]
    if "moves" in label and "outwards" in label:
        # One step of the walk; the whole walk is rebuilt once, at the first step.
        if offset > 0.0:
            return []
        return list(
            _mobility(
                target,
                MOBILITY_STEP_LENGTH_M,
                MOBILITY_STEPS,
                MOBILITY_STEP_INTERVAL_S,
            )
        )
    raise ValueError(f"cannot re-aim an event labelled {label!r}")


def _shift(event: ScheduledEvent, offset: float) -> ScheduledEvent:
    if not offset:
        return event
    return ScheduledEvent(event.time_s + offset, event.action, event.label)


def _centre_of(network: MeshNetwork) -> tuple[float, float]:
    """The mesh's centre of mass, where a re-aimed interference zone is placed."""
    positions = [network.node(node_id).position for node_id in network.node_ids()]
    return (
        sum(x for x, _ in positions) / len(positions),
        sum(y for _, y in positions) / len(positions),
    )


#: The topologies the study runs on. The 4×4 grid carries the confirmatory runs; the
#: rest are the secondary runs of §4, which generalise and never refute.
TOPOLOGIES: dict[str, Callable[[], MeshNetwork]] = {
    "4x4_grid": default_topology,
    "3x3_grid": lambda: grid_topology(3, 3),
    "5x5_grid": lambda: grid_topology(5, 5),
    "16_random": random_topology,
}


def scenario_on(scenario_id: str, topology_name: str = "4x4_grid") -> Scenario:
    """One scenario on one named topology, re-aimed by role where it has to be."""
    scenario = get_scenario(scenario_id)
    if topology_name == "4x4_grid":
        return scenario
    try:
        topology = TOPOLOGIES[topology_name]
    except KeyError:
        raise KeyError(
            f"unknown topology {topology_name!r}; known: {sorted(TOPOLOGIES)}"
        ) from None
    if not scenario.events:
        # The negative control has no fault to aim; only its topology changes.
        return Scenario(
            id=scenario.id,
            name=scenario.name,
            cause_label=scenario.cause_label,
            description=scenario.description,
            topology=topology,
        )
    return retarget(scenario, topology)
