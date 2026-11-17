"""Tests for the TQ metric and the routing table.

The sliding window is 10 s and the OGM interval 1.0 s, so a node expects 10 OGMs
from each neighbour per window and TQ is simply "how many of those 10 arrived".
"""

from __future__ import annotations

import pytest

from meshsim.network import line_topology
from meshsim.protocol import (
    HOP_PENALTY_FACTOR,
    TQ_HOP_PENALTY,
    TQ_MAX_VALUE,
    TQTable,
    compute_routes,
)

NOW = 20.0  # far enough in that the window is full


def fill_tq(network, tq_table: TQTable, now: float, quality: float = 1.0) -> None:
    """Give every real link a TQ of ``quality`` in both directions, by hand."""
    received = round(10 * quality)
    for u, v in network.graph.edges():
        for receiver, sender in ((u, v), (v, u)):
            for k in reversed(range(received)):
                tq_table.record_reception(receiver, sender, now - k)


# --- the TQ metric (B2) ----------------------------------------------------------


def test_all_expected_ogms_received_gives_tq_one() -> None:
    tq = TQTable(window_s=10.0)
    for k in reversed(range(10)):
        tq.record_reception("A", "G", NOW - k)
    assert tq.tq("A", "G", NOW, 1.0) == pytest.approx(1.0)


def test_half_the_ogms_received_gives_tq_one_half() -> None:
    tq = TQTable(window_s=10.0)
    for k in reversed(range(5)):
        tq.record_reception("A", "G", NOW - k)
    assert tq.tq("A", "G", NOW, 1.0) == pytest.approx(0.5)


def test_tq_of_an_unheard_neighbour_is_zero() -> None:
    tq = TQTable(window_s=10.0)
    assert tq.tq("A", "G", NOW, 1.0) == 0.0


def test_receptions_age_out_so_a_dead_node_decays_to_zero() -> None:
    """The reason the window is measured in time, not in a count of OGMs."""
    tq = TQTable(window_s=10.0)
    for k in reversed(range(10)):
        tq.record_reception("A", "G", NOW - k)
    assert tq.tq("A", "G", NOW, 1.0) == pytest.approx(1.0)
    # G dies at NOW; 11 s later nothing it ever sent is still in the window.
    assert tq.tq("A", "G", NOW + 11.0, 1.0) == 0.0


def test_tq_decays_gradually_rather_than_falling_off_a_cliff() -> None:
    tq = TQTable(window_s=10.0)
    for k in reversed(range(10)):
        tq.record_reception("A", "G", NOW - k)
    halfway = tq.tq("A", "G", NOW + 5.0, 1.0)
    assert 0.0 < halfway < 1.0


def test_a_shorter_ogm_interval_expects_more_ogms() -> None:
    """Halving the interval doubles the expectation, so TQ reacts twice as fast."""
    tq = TQTable(window_s=10.0)
    assert tq.expected_count(NOW, 1.0) == 10
    assert tq.expected_count(NOW, 0.5) == 20


def test_warmup_correction_keeps_early_tq_realistic() -> None:
    """At t = 3 s only 3 OGMs can have been sent, so 3 receptions must mean TQ 1.0."""
    tq = TQTable(window_s=10.0)
    for k in reversed(range(3)):
        tq.record_reception("A", "G", 3.0 - k)
    assert tq.tq("A", "G", 3.0, 1.0) == pytest.approx(1.0)


# --- routing (B3) ----------------------------------------------------------------


def test_routes_follow_the_line_to_the_gateway() -> None:
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    routes = compute_routes(net, tq, NOW)
    assert routes.path_to_gateway("C") == ["C", "B", "A", "G"]
    assert routes.next_hop("C") == "B"
    assert routes.next_hop("A") == "G"
    assert routes.next_hop("G") is None  # the gateway forwards to nobody


def test_path_tq_is_the_product_over_hops_with_one_penalty_per_forwarding() -> None:
    """Path TQ = product of per-hop TQ, penalised once per *forwarding* (B2/B3).

    batman-adv charges TQ_HOP_PENALTY when a node re-broadcasts an OGM, so a direct
    neighbour of the gateway pays nothing and an h-hop path pays h-1 penalties.
    """
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW, quality=0.5)
    routes = compute_routes(net, tq, NOW)
    p = HOP_PENALTY_FACTOR
    assert routes.quality("A") == pytest.approx(0.5)  # one hop, no forwarding
    assert routes.quality("B") == pytest.approx(0.25 * p)  # two hops, one forwarding
    assert routes.quality("C") == pytest.approx(0.125 * p**2)  # three hops, two


def test_the_hop_penalty_is_batman_advs_default() -> None:
    """The constant is the real one, not a tuned value: 15/255 (to cite in the paper)."""
    assert TQ_HOP_PENALTY == 15
    assert TQ_MAX_VALUE == 255
    assert HOP_PENALTY_FACTOR == pytest.approx(240 / 255)


def test_the_penalty_makes_a_shorter_path_win_a_tie() -> None:
    """Why the penalty exists: without it, a longer path of equal TQ product ties.

    Two routes reach the gateway with the same product of per-hop TQ values, one over
    one hop and one over two. Before the penalty the metric was indifferent and the
    winner came out of Dijkstra's tie-breaking (i.e. out of noise); now the shorter
    path wins by 5.9 %, which is larger than the ~3 % sampling noise of TQ itself.
    """
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW, quality=1.0)
    routes = compute_routes(net, tq, NOW)
    assert routes.quality("A") > routes.quality("B")
    assert routes.quality("A") / routes.quality("B") == pytest.approx(1 / HOP_PENALTY_FACTOR)


def test_a_node_nobody_has_heard_has_no_route() -> None:
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    # B stops being heard by anyone: C is cut off behind it.
    stale = TQTable(window_s=10.0)
    for receiver, sender in tq.links(NOW):
        if "B" in (receiver, sender):
            continue
        for k in reversed(range(10)):
            stale.record_reception(receiver, sender, NOW - k)
    routes = compute_routes(net, stale, NOW)
    assert routes.path_to_gateway("A") == ["A", "G"]
    assert routes.path_to_gateway("C") is None
    assert routes.quality("C") == 0.0
    assert routes.next_hop("C") is None


def test_routing_uses_heard_neighbours_not_the_true_graph() -> None:
    """A dead node stays in the routing table until its OGMs age out.

    This is the detection delay the OGM interval controls; without it a failure
    would be noticed instantly and `set_ogm_interval` would be a free action.
    """
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW)
    net.fail_node("A")  # A is gone from the real graph immediately
    routes = compute_routes(net, tq, NOW)
    assert routes.path_to_gateway("C") == ["C", "B", "A", "G"]  # still believed
    # 11 s later nothing A sent is in the window any more, and the route is dropped.
    assert compute_routes(net, tq, NOW + 11.0).path_to_gateway("C") is None


def test_min_tq_filters_out_bad_links() -> None:
    net = line_topology()
    tq = TQTable(window_s=10.0)
    fill_tq(net, tq, NOW, quality=0.3)
    assert compute_routes(net, tq, NOW, min_tq=0.0).path_to_gateway("C") is not None
    assert compute_routes(net, tq, NOW, min_tq=0.5).path_to_gateway("C") is None


def test_missing_gateway_is_an_error() -> None:
    net = line_topology()
    net.gateway_id = None
    with pytest.raises(ValueError):
        compute_routes(net, TQTable(), NOW)
