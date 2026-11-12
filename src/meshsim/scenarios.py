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
* **S3** mobility and **S6** overlap are built on D6; S6 is the union of the S2 and S5
  events with the label `interference+grayhole`, which is why `events` is a plain tuple.

Known limitation (to fix before the secondary runs of §4): the node ids below are those of
the 4×4 grid, so a scenario cannot yet be re-targeted at the 9- or 25-node topologies. Those
runs need the fault node to be chosen by *role* ("a gateway neighbour") rather than by id.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from meshsim.network import (
    InterferenceZone,
    MeshNetwork,
    NodeBehaviour,
    grid_topology,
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


def _interference() -> ScheduledEvent:
    zone = InterferenceZone(
        center_x=INTERFERENCE_CENTER[0],
        center_y=INTERFERENCE_CENTER[1],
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

#: Every scenario by id. S3 and S6 are added on D6.
SCENARIOS: dict[str, Scenario] = {
    scenario.id: scenario
    for scenario in (S1_FAILURE, S2_INTERFERENCE, S4_BLACKHOLE, S5_GRAYHOLE, NEGATIVE_CONTROL)
}

#: The scenarios the confirmatory runs use, in order (S3 and S6 join them on D6).
FAULT_SCENARIO_IDS: tuple[str, ...] = ("S1", "S2", "S4", "S5")


def get_scenario(scenario_id: str) -> Scenario:
    """Look up a scenario by id, with a clear error listing what exists."""
    try:
        return SCENARIOS[scenario_id]
    except KeyError:
        raise KeyError(
            f"unknown scenario {scenario_id!r}; known: {sorted(SCENARIOS)}"
        ) from None
