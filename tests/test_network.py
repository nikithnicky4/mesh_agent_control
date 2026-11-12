"""Tests for the topology and link model.

Every test uses the 4-node line topology G - A - B - C at 80 m spacing, so each
expected result can be checked by hand:

    G(0,0)  --80m--  A(80,0)  --80m--  B(160,0)  --80m--  C(240,0)

At the default 20 dBm the range is 100 m. 80 m < 100 m, so neighbours are linked;
160 m > 100 m, so G cannot hear B. The graph is therefore exactly a path.
"""

from __future__ import annotations

import math

import pytest

from meshsim.network import (
    DEFAULT_BASE_LOSS,
    InterferenceZone,
    MeshNetwork,
    Node,
    NodeState,
    grid_topology,
    line_topology,
    range_for,
)


# --- the range model (A3) --------------------------------------------------------


def test_range_at_reference_power_is_100_m() -> None:
    assert range_for(20.0) == pytest.approx(100.0)


def test_losing_9_db_halves_the_range() -> None:
    """With path loss exponent 3, -9 dB is a factor 10**-0.3 = 1/2 in range."""
    assert range_for(11.0) == pytest.approx(50.0, abs=0.2)


def test_range_increases_with_power() -> None:
    assert range_for(5.0) < range_for(12.0) < range_for(20.0)


# --- the link rule (A3, A4) ------------------------------------------------------


def test_line_topology_links_only_immediate_neighbours() -> None:
    net = line_topology()
    assert set(map(frozenset, net.graph.edges())) == {
        frozenset({"G", "A"}),
        frozenset({"A", "B"}),
        frozenset({"B", "C"}),
    }
    assert not net.graph.has_edge("G", "B")  # 160 m apart, out of range
    assert net.is_connected()


def test_links_are_symmetric() -> None:
    net = line_topology()
    assert "A" in net.neighbors("G")
    assert "G" in net.neighbors("A")


def test_link_uses_the_smaller_of_the_two_ranges() -> None:
    """A4: weakening only A must drop the G-A link, even though G still reaches 100 m."""
    net = line_topology()
    net.set_tx_power("A", 15.0)  # range = 100 * 10**(-5/30) = 68 m < 80 m
    assert range_for(15.0) < 80.0
    assert not net.graph.has_edge("G", "A")
    assert not net.graph.has_edge("A", "B")
    assert "A" in net.isolated_nodes()
    assert not net.is_connected()


def test_tx_power_outside_the_action_menu_is_rejected() -> None:
    net = line_topology()
    with pytest.raises(ValueError):
        net.set_tx_power("A", 30.0)


def test_nodes_on_different_channels_cannot_hear_each_other() -> None:
    """Moving a single node off the common channel isolates it (unsafe-plan case)."""
    net = line_topology()
    net.set_channel("C", 6)
    assert not net.graph.has_edge("B", "C")
    assert net.isolated_nodes() == ["C"]


def test_whole_mesh_can_change_channel_together() -> None:
    net = line_topology()
    for node_id in net.node_ids():
        net.set_channel(node_id, 11)
    assert net.graph.number_of_edges() == 3
    assert net.is_connected()


# --- node failure (S1) -----------------------------------------------------------


def test_failed_node_has_no_links_and_splits_the_line() -> None:
    net = line_topology()
    net.fail_node("A")
    assert net.node("A").state is NodeState.DOWN
    assert "A" not in net.graph  # a dead node transmits nothing
    assert net.neighbors("A") == []
    assert net.up_node_ids() == ["G", "B", "C"]
    assert not net.is_connected()  # G is cut off from B and C
    assert net.isolated_nodes() == ["G"]


def test_reviving_a_node_restores_its_links() -> None:
    net = line_topology()
    net.fail_node("A")
    net.revive_node("A")
    assert net.graph.number_of_edges() == 3
    assert net.is_connected()


# --- mobility (S3) ---------------------------------------------------------------


def test_moving_a_node_out_of_range_breaks_its_links() -> None:
    net = line_topology()
    net.move_node("C", 400.0, 0.0)  # 240 m from B, far out of range
    assert not net.graph.has_edge("B", "C")
    assert net.isolated_nodes() == ["C"]


# --- the loss model (A5) ---------------------------------------------------------


def test_healthy_links_carry_the_base_loss() -> None:
    net = line_topology()
    assert net.link_loss("G", "A") == pytest.approx(DEFAULT_BASE_LOSS)


def test_missing_link_has_loss_one() -> None:
    net = line_topology()
    assert net.link_loss("G", "B") == 1.0


def test_interference_zone_adds_loss_to_links_touching_it() -> None:
    """A 30 m circle around B hits the A-B and B-C links, not G-A."""
    net = line_topology()
    net.add_interference_zone(
        InterferenceZone(center_x=160.0, center_y=0.0, radius_m=30.0, extra_loss=0.4)
    )
    assert net.link_loss("A", "B") == pytest.approx(DEFAULT_BASE_LOSS + 0.4)
    assert net.link_loss("B", "C") == pytest.approx(DEFAULT_BASE_LOSS + 0.4)
    assert net.link_loss("G", "A") == pytest.approx(DEFAULT_BASE_LOSS)


def test_interference_is_channel_specific() -> None:
    """Noise on channel 1 does not touch a mesh that has moved to channel 11."""
    net = line_topology()
    net.add_interference_zone(
        InterferenceZone(
            center_x=160.0, center_y=0.0, radius_m=30.0, extra_loss=0.4, channel=1
        )
    )
    for node_id in net.node_ids():
        net.set_channel(node_id, 11)
    assert net.link_loss("A", "B") == pytest.approx(DEFAULT_BASE_LOSS)


def test_broadband_interference_hits_every_channel() -> None:
    net = line_topology()
    net.add_interference_zone(
        InterferenceZone(
            center_x=160.0, center_y=0.0, radius_m=30.0, extra_loss=0.4, channel=None
        )
    )
    for node_id in net.node_ids():
        net.set_channel(node_id, 11)
    assert net.link_loss("A", "B") == pytest.approx(DEFAULT_BASE_LOSS + 0.4)


def test_loss_is_clipped_at_one() -> None:
    net = line_topology()
    net.add_interference_zone(
        InterferenceZone(center_x=160.0, center_y=0.0, radius_m=30.0, extra_loss=5.0)
    )
    assert net.link_loss("A", "B") == 1.0


# --- digital twin support --------------------------------------------------------


def test_copy_is_independent_of_the_original() -> None:
    """The validator replays plans on a copy; it must not touch the live network."""
    net = line_topology()
    twin = net.copy()
    twin.fail_node("A")
    assert not twin.is_connected()
    assert net.is_connected()
    assert net.node("A").state is NodeState.UP


# --- the 16-node results topology ------------------------------------------------


def test_grid_topology_is_a_4_neighbour_grid() -> None:
    net = grid_topology(4, 4)
    assert len(net.node_ids()) == 16
    assert net.is_connected()
    assert net.gateway_id == "n00"
    assert sorted(net.neighbors("n00")) == ["n01", "n10"]  # corner: 2 neighbours
    assert sorted(net.neighbors("n11")) == ["n01", "n10", "n12", "n21"]  # interior: 4
    assert not net.graph.has_edge("n00", "n11")  # diagonal 113 m > 100 m range


# --- bookkeeping -----------------------------------------------------------------


def test_duplicate_node_id_is_rejected() -> None:
    net = MeshNetwork([Node("G", 0.0, 0.0)])
    with pytest.raises(ValueError):
        net.add_node(Node("G", 10.0, 0.0))


def test_unknown_node_id_is_rejected() -> None:
    net = line_topology()
    with pytest.raises(KeyError):
        net.node("Z")


def test_edge_stores_the_distance() -> None:
    net = line_topology()
    assert net.graph["G"]["A"]["distance_m"] == pytest.approx(80.0)
    assert net.graph["B"]["C"]["distance_m"] == pytest.approx(math.hypot(80.0, 0.0))
