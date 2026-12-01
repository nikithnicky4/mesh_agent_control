"""Tests for the per-node (local) blacklist at route selection.

The decentralised arm's only action against an attacker is local: node *i* stops
routing **its own** traffic through neighbour *j*, and nobody else is affected. That
difference in blast radius is the architectural claim amendment A11 tests, so it is
pinned down here rather than assumed.

A new file rather than additions to ``test_protocol.py``, because the plan (section
8.5) requires the existing tests to pass *unchanged* when the routing layer is
touched.
"""

from __future__ import annotations

import pytest

from meshsim.network import grid_topology, line_topology
from meshsim.protocol import TQTable, compute_routes

NOW = 20.0


def fill_tq(network, tq_table: TQTable, now: float, quality: float = 1.0) -> None:
    """Give every real link a TQ of ``quality`` in both directions, by hand."""
    received = round(10 * quality)
    for u, v in network.graph.edges():
        for receiver, sender in ((u, v), (v, u)):
            for k in reversed(range(received)):
                tq_table.record_reception(receiver, sender, now - k)


def line() -> tuple:
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    return net, tq


# --- the change must be invisible when unused ------------------------------------


def test_no_local_blacklist_is_identical_to_not_passing_one() -> None:
    """The centralised results must reproduce byte-identically (section 8.5)."""
    net, tq = line()
    base = compute_routes(net, tq, NOW)
    for empty in (None, {}, {"B": []}, {"B": set()}):
        other = compute_routes(net, tq, NOW, local_blacklist=empty)
        assert other.paths == base.paths
        assert other.path_tq == base.path_tq


# --- local means local -----------------------------------------------------------


def test_a_local_blacklist_only_moves_the_banning_nodes_own_route() -> None:
    """B bans A. B must reroute; A and C's own next hops are not B's business."""
    net = grid_topology(3)  # 3x3, gateway n00
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    before = compute_routes(net, tq, NOW)
    assert before.next_hop("n11") in {"n01", "n10"}

    banned = before.next_hop("n11")
    after = compute_routes(net, tq, NOW, local_blacklist={"n11": [banned]})

    # n11 moved off its banned next hop...
    assert after.next_hop("n11") != banned
    assert after.path_to_gateway("n11") is not None
    # ...and the banned node itself still has its own route out.
    assert after.path_to_gateway(banned) == before.path_to_gateway(banned)


def test_other_nodes_may_still_use_a_locally_blacklisted_neighbour() -> None:
    """The whole point: one node's decision does not remove a node for everybody."""
    net = grid_topology(3)
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    before = compute_routes(net, tq, NOW)

    # n10 is a direct neighbour of the gateway, so it is somebody's best next hop.
    users_before = {n for n in before.paths if before.next_hop(n) == "n10"}
    assert users_before, "fixture assumption: some node routes via n10"

    victim = sorted(users_before)[0]
    after = compute_routes(net, tq, NOW, local_blacklist={victim: ["n10"]})

    assert after.next_hop(victim) != "n10"
    still_using = {n for n in after.paths if after.next_hop(n) == "n10"}
    assert still_using == users_before - {victim}


def test_a_global_blacklist_removes_the_node_for_everybody() -> None:
    """The contrast the paper draws, asserted rather than described."""
    net = grid_topology(3)
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    after = compute_routes(net, tq, NOW, blacklist=["n10"])
    assert not [n for n in after.paths if after.next_hop(n) == "n10"]


# --- it is enforced at every hop, not only the first -----------------------------


def test_a_ban_is_enforced_where_the_banning_node_forwards() -> None:
    """On the line G-A-B-C, if B bans A then C loses its route too.

    C's path ran C -> B -> A -> G. B refuses to forward via A, and B is the only way
    onward for C, so the ban propagates through the routing protocol exactly as the
    design claims -- nobody told C anything.
    """
    net, tq = line()
    before = compute_routes(net, tq, NOW)
    assert before.path_to_gateway("C") == ["C", "B", "A", "G"]

    after = compute_routes(net, tq, NOW, local_blacklist={"B": ["A"]})
    assert after.path_to_gateway("B") is None
    assert after.path_to_gateway("C") is None
    # A and G are upstream of the ban and keep their routes.
    assert after.path_to_gateway("A") == ["A", "G"]


def test_banning_a_node_that_is_not_my_neighbour_changes_nothing() -> None:
    """Hearsay cannot be acted on: a ban only bites on an edge that exists."""
    net, tq = line()
    base = compute_routes(net, tq, NOW)
    after = compute_routes(net, tq, NOW, local_blacklist={"C": ["G"]})
    assert after.paths == base.paths


def test_several_nodes_can_ban_independently() -> None:
    net = grid_topology(4)
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    before = compute_routes(net, tq, NOW)
    bans = {n: [before.next_hop(n)] for n in ("n11", "n22") if before.next_hop(n)}
    after = compute_routes(net, tq, NOW, local_blacklist=bans)
    for node_id, banned in bans.items():
        assert after.next_hop(node_id) not in banned


def test_local_and_global_blacklists_compose() -> None:
    net = grid_topology(3)
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    routes = compute_routes(
        net, tq, NOW, blacklist=["n01"], local_blacklist={"n11": ["n10"]}
    )
    assert not [n for n in routes.paths if routes.next_hop(n) == "n01"]
    assert routes.next_hop("n11") != "n10"


def test_the_gateway_is_unaffected_by_anyone_elses_ban() -> None:
    net, tq = line()
    routes = compute_routes(net, tq, NOW, local_blacklist={"A": ["G"], "B": ["A"]})
    assert routes.path_to_gateway("G") == ["G"]
    assert routes.quality("G") == pytest.approx(1.0)
