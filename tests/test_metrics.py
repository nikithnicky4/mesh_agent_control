"""Tests for the metric definitions, especially the ones frozen in the preregistration.

These use synthetic packet outcomes rather than a simulation run, so each rule is
checked against a sequence that can be read off by hand.
"""

from __future__ import annotations

import pytest

from meshsim.metrics import MetricsCollector
from meshsim.traffic import PacketOutcome


def packets(collector: MetricsCollector, start: float, end: float, delivered: bool) -> None:
    """Add one packet per second in [start, end) with a fixed outcome."""
    for t in range(int(start), int(end)):
        collector.record_packet(
            PacketOutcome(
                source="A", destination="G", sent_at=float(t), delivered=delivered
            )
        )


def collector_with_flapping_recovery() -> MetricsCollector:
    """Healthy, then a fault, then buckets that alternate before settling.

    Buckets of 5 s after the fault at t=100:
      100-105 lost | 105-110 ok | 110-115 lost | 115-120 ok | 120+ ok
    A rule that accepts a single good bucket recovers at 5 s; a rule that needs two
    consecutive ones recovers at 15 s, which is when delivery actually holds.
    """
    collector = MetricsCollector()
    packets(collector, 0, 100, delivered=True)
    packets(collector, 100, 105, delivered=False)
    packets(collector, 105, 110, delivered=True)
    packets(collector, 110, 115, delivered=False)
    packets(collector, 115, 130, delivered=True)
    return collector


def test_single_bucket_rule_recovers_on_the_first_lucky_bucket() -> None:
    collector = collector_with_flapping_recovery()
    assert collector.recovery_time_s(100.0, sustained_buckets=1) == pytest.approx(5.0)


def test_sustained_rule_waits_for_delivery_that_holds() -> None:
    """The default: two consecutive buckets, i.e. one TQ window held above target."""
    collector = collector_with_flapping_recovery()
    assert collector.recovery_time_s(100.0) == pytest.approx(15.0)


def test_recovery_time_reports_the_start_of_the_sustained_run() -> None:
    """Not the end of it -- recovery began when the first good bucket began."""
    collector = collector_with_flapping_recovery()
    recovery = collector.recovery_time_s(100.0, sustained_buckets=3)
    assert recovery == pytest.approx(15.0)


def test_never_recovering_is_none_not_zero() -> None:
    collector = MetricsCollector()
    packets(collector, 0, 100, delivered=True)
    packets(collector, 100, 200, delivered=False)
    assert collector.recovery_time_s(100.0) is None


def test_recovery_is_measured_against_pre_fault_pdr_not_one() -> None:
    """A mesh that only ever reached 0.5 has recovered when it is back near 0.5.

    Against a fixed target of 1.0 this run would never recover at all, although
    nothing is wrong with it any more.
    """
    collector = MetricsCollector()
    for t in range(0, 100):
        collector.record_packet(
            PacketOutcome("A", "G", float(t), delivered=(t % 2 == 0))
        )
    packets(collector, 100, 110, delivered=False)
    for t in range(110, 140):  # 0.8 per bucket: below 1.0, far above the 0.475 target
        collector.record_packet(
            PacketOutcome("A", "G", float(t), delivered=(t % 5 != 0))
        )
    assert collector.pdr(end_s=100.0) == pytest.approx(0.5)
    assert collector.recovery_time_s(100.0) == pytest.approx(10.0)


def test_pdr_counts_only_packets_that_were_sent() -> None:
    collector = MetricsCollector()
    packets(collector, 0, 10, delivered=True)
    packets(collector, 10, 20, delivered=False)
    assert collector.pdr() == pytest.approx(0.5)


def test_empty_window_reports_zero_not_an_error() -> None:
    collector = MetricsCollector()
    packets(collector, 0, 10, delivered=True)
    assert collector.pdr(start_s=50.0) == 0.0


def test_buckets_without_packets_are_omitted_not_reported_as_zero() -> None:
    """A gap must mean "nothing was sent", never "nothing arrived"."""
    collector = MetricsCollector()
    packets(collector, 0, 5, delivered=True)
    packets(collector, 20, 25, delivered=True)
    starts = [start for start, _ in collector.pdr_series(5.0)]
    assert starts == [0.0, 20.0]


def test_overhead_counts_one_transmission_per_broadcast() -> None:
    collector = MetricsCollector()
    collector.record_ogm()
    collector.record_ogm(count=9)
    assert collector.ogm_transmissions == 10
    assert collector.control_overhead_bytes() == 10 * 52


def test_drop_reasons_are_counted_per_cause() -> None:
    collector = MetricsCollector()
    for reason in ("blackhole", "blackhole", "link_loss"):
        collector.record_packet(
            PacketOutcome("A", "G", 1.0, delivered=False, drop_reason=reason)
        )
    assert collector.drop_reasons() == {"blackhole": 2, "link_loss": 1}
