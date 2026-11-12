"""The data plane: one packet walking from a source to the gateway.

Separate from ``simulation.py`` on purpose -- this module contains no time and no
SimPy, so the fate of a packet can be tested directly with a seeded RNG, and the
digital twin can replay traffic without touching the live event loop.

A packet dies in one of four ways, and the distinction is the whole diagnosis
problem of the paper:

``no_route``   routing has no path to the gateway (e.g. the mesh is split).
``link_loss``  a hop was lost on the radio -- base loss, or interference (A5).
``blackhole``  a live, routing-honest forwarder discarded it (C2).
``grayhole``   the same, but only for a fraction of packets, so it *looks like*
               interference. Telling these two apart is RQ1.

The source's own behaviour is never applied: an attacker dropping the packets it
generates itself harms nobody and is not part of the threat model.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from meshsim.network import MeshNetwork, NodeBehaviour

# Per-hop store-and-forward delay. At 1 s simulation resolution (A1) delay is not
# modelled in detail; this is a constant per hop so that end-to-end delay still
# reflects path length, which is what the controller can influence.
PER_HOP_DELAY_S = 0.01

# One data packet on the wire, for overhead accounting next to OGM_SIZE_BYTES.
DATA_SIZE_BYTES = 512


@dataclass
class PacketOutcome:
    """What happened to one data packet."""

    source: str
    destination: str
    sent_at: float
    delivered: bool
    hops: int = 0
    delay_s: float = 0.0
    drop_reason: str | None = None
    dropped_at: str | None = None

    @property
    def path_len(self) -> int:
        """Number of hops the packet actually completed before its fate was decided."""
        return self.hops


def forward_packet(
    network: MeshNetwork,
    route: list[str] | None,
    rng: random.Random,
    *,
    source: str,
    destination: str,
    now: float = 0.0,
    per_hop_delay_s: float = PER_HOP_DELAY_S,
) -> PacketOutcome:
    """Walk one packet along ``route`` and decide whether it arrives.

    ``route`` is the hop list produced by the routing table, which may be up to one
    routing interval out of date. A stale route is not corrected here: the packet is
    simply sent down it and dies on a link that no longer exists (``link_loss``,
    since ``link_loss()`` returns 1.0 for a missing edge). That is what a real node
    would do, and the resulting loss is exactly the symptom the controller observes.
    """
    outcome = PacketOutcome(
        source=source, destination=destination, sent_at=now, delivered=False
    )

    if route is None or len(route) < 2 or route[0] != source or route[-1] != destination:
        outcome.drop_reason = "no_route"
        outcome.dropped_at = source
        return outcome

    if not network.node(source).is_up:
        outcome.drop_reason = "node_down"
        outcome.dropped_at = source
        return outcome

    for hop_index in range(len(route) - 1):
        sender, receiver = route[hop_index], route[hop_index + 1]

        # Intermediate nodes decide whether to forward at all. The source (hop 0)
        # is exempt, and the destination never forwards.
        if hop_index > 0:
            forwarder = network.node(sender)
            if not forwarder.is_up:
                outcome.drop_reason = "node_down"
                outcome.dropped_at = sender
                return outcome
            if forwarder.drops_data and rng.random() < forwarder.data_drop_probability:
                outcome.drop_reason = (
                    "blackhole"
                    if forwarder.behaviour is NodeBehaviour.BLACKHOLE
                    else "grayhole"
                )
                outcome.dropped_at = sender
                return outcome

        if rng.random() < network.link_loss(sender, receiver):
            outcome.drop_reason = "link_loss"
            outcome.dropped_at = sender
            return outcome

        outcome.hops += 1
        outcome.delay_s += per_hop_delay_s

    outcome.delivered = True
    return outcome
