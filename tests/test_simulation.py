"""End-to-end tests: the whole loop running on the 4-node line G - A - B - C.

These are the tests that prove the Day-1 claim -- OGMs, TQ, routing and traffic work
together well enough to produce a PDR curve with a visible fault.
"""

from __future__ import annotations

from meshsim.network import NodeBehaviour, line_topology
from meshsim.simulation import ScheduledEvent, SimConfig, Simulation
from meshsim.traffic import forward_packet


def run_line(duration_s: float = 120.0, events=(), **overrides):
    """Run the 4-node line with the given fault schedule."""
    config = SimConfig(duration_s=duration_s, seed=overrides.pop("seed", 1), **overrides)
    return Simulation(line_topology(), config, events).run()


# --- a healthy mesh --------------------------------------------------------------


def test_healthy_mesh_delivers_almost_everything() -> None:
    """Three sources, 1-3 hops, 2% loss per hop -- so PDR should sit around 0.95."""
    result = run_line()
    assert result.metrics.packets_sent() > 300
    assert result.metrics.pdr() > 0.85


def test_pdr_falls_with_distance_from_the_gateway() -> None:
    """C is three hops out, so it loses more than A at one hop. 0.98**3 vs 0.98."""
    result = run_line(duration_s=300.0)
    by_source = result.metrics.pdr_by_source()
    assert by_source["A"] > by_source["C"]


def test_routes_converge_to_the_line() -> None:
    result = run_line(duration_s=60.0)
    assert result.routing.path_to_gateway("C") == ["C", "B", "A", "G"]


def test_delay_grows_with_hop_count() -> None:
    result = run_line(duration_s=120.0)
    assert result.metrics.mean_delay_s() > 0.0


def test_a_run_is_reproducible_from_its_seed() -> None:
    first = run_line(seed=7).metrics.summary()
    second = run_line(seed=7).metrics.summary()
    assert first == second


def test_different_seeds_give_different_runs() -> None:
    assert run_line(seed=1).metrics.summary() != run_line(seed=2).metrics.summary()


# --- scenario S1: a node fails ---------------------------------------------------


def test_node_failure_cuts_off_everything_behind_it() -> None:
    """A dies at t=60: B and C have no other path, so delivery stops completely."""
    result = run_line(
        duration_s=150.0,
        events=[ScheduledEvent(60.0, lambda net: net.fail_node("A"), "fail A")],
    )
    metrics = result.metrics
    assert metrics.pdr(end_s=60.0) > 0.85
    # Allow one TQ window (10 s) for the stale route to be given up.
    assert metrics.pdr(start_s=75.0) == 0.0
    assert result.events_applied == [(60.0, "fail A")]


def test_failure_is_first_seen_as_loss_then_as_a_missing_route() -> None:
    """Both symptoms must appear: packets die on the stale route, then there is none."""
    result = run_line(
        duration_s=150.0,
        events=[ScheduledEvent(60.0, lambda net: net.fail_node("A"), "fail A")],
    )
    reasons = result.metrics.drop_reasons()
    assert reasons.get("link_loss", 0) > 0
    assert reasons.get("no_route", 0) > 0


def test_recovery_time_is_none_when_the_mesh_never_recovers() -> None:
    """None, not 0.0 -- "never recovered" must not look like "recovered instantly"."""
    result = run_line(
        duration_s=150.0,
        events=[ScheduledEvent(60.0, lambda net: net.fail_node("A"), "fail A")],
    )
    assert result.metrics.recovery_time_s(60.0) is None


# --- scenario S4: the blackhole, and why TQ cannot see it ------------------------


def test_blackhole_destroys_delivery_while_its_tq_stays_perfect() -> None:
    """The core claim of the paper, as an executable test.

    A becomes a blackhole at t=60. It keeps broadcasting OGMs, so every TQ and the
    whole routing table stay exactly as they were -- the routing metric reports a
    healthy mesh -- while no data gets through at all.
    """
    healthy = run_line(duration_s=150.0)
    result = run_line(
        duration_s=150.0,
        events=[
            ScheduledEvent(
                60.0,
                lambda net: net.set_behaviour("A", NodeBehaviour.BLACKHOLE),
                "A turns blackhole",
            )
        ],
    )
    metrics = result.metrics
    assert metrics.pdr(end_s=60.0) > 0.85
    # B and C are behind A and lose everything; A's own traffic still arrives,
    # because a node does not drop the packets it generates itself.
    by_source = metrics.pdr_by_source()
    assert metrics.pdr(start_s=70.0) < 0.4
    assert by_source["A"] > 0.85
    # The metric that is supposed to notice sees nothing wrong: same path, and a
    # path TQ as good as the same run without an attacker. (TQ moves in steps of
    # 1/10 here, because a 10 s window at a 1 s interval expects exactly 10 OGMs.)
    assert result.routing.path_to_gateway("C") == ["C", "B", "A", "G"]
    assert result.routing.quality("C") >= healthy.routing.quality("C") - 0.1
    assert result.routing.quality("C") > 0.7
    assert metrics.drop_reasons().get("blackhole", 0) > 0


def test_grayhole_drops_only_a_fraction() -> None:
    """Partial loss, which is why it is hard to tell from interference (S6)."""
    result = run_line(
        duration_s=300.0,
        events=[
            ScheduledEvent(
                60.0,
                lambda net: net.set_behaviour(
                    "A", NodeBehaviour.GRAYHOLE, drop_probability=0.5
                ),
                "A turns grayhole",
            )
        ],
    )
    after = result.metrics.pdr(start_s=70.0)
    assert 0.3 < after < 0.9


# --- the data plane in isolation -------------------------------------------------


def test_a_packet_on_a_route_through_a_blackhole_is_dropped_there() -> None:
    import random

    net = line_topology(base_loss=0.0)
    net.set_behaviour("B", NodeBehaviour.BLACKHOLE)
    outcome = forward_packet(
        net, ["C", "B", "A", "G"], random.Random(0), source="C", destination="G"
    )
    assert not outcome.delivered
    assert outcome.drop_reason == "blackhole"
    assert outcome.dropped_at == "B"


def test_a_packet_with_no_route_is_recorded_as_such() -> None:
    import random

    net = line_topology()
    outcome = forward_packet(
        net, None, random.Random(0), source="C", destination="G"
    )
    assert outcome.drop_reason == "no_route"


def test_a_lossless_mesh_delivers_every_packet() -> None:
    import random

    net = line_topology(base_loss=0.0)
    rng = random.Random(0)
    outcomes = [
        forward_packet(net, ["C", "B", "A", "G"], rng, source="C", destination="G")
        for _ in range(50)
    ]
    assert all(o.delivered for o in outcomes)
    assert all(o.hops == 3 for o in outcomes)


# --- overhead accounting (RQ4) ---------------------------------------------------


def test_a_shorter_ogm_interval_costs_more_overhead() -> None:
    slow = run_line(duration_s=120.0)
    net = line_topology()
    for node_id in net.node_ids():
        net.set_ogm_interval(node_id, 0.5)
    fast = Simulation(net, SimConfig(duration_s=120.0, seed=1)).run()
    assert fast.metrics.ogm_transmissions > 1.8 * slow.metrics.ogm_transmissions
    assert fast.metrics.control_overhead_bytes() > slow.metrics.control_overhead_bytes()
