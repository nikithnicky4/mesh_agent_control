"""Collecting what a run produced: PDR, delay, overhead, recovery time.

Keeps every packet outcome rather than running totals, because the paper needs PDR
*over time* (to show a fault and a recovery), per-source PDR (to show that only the
nodes behind the attacker are affected) and a breakdown by drop reason (to check a
diagnosis against ground truth). Those cannot be reconstructed from a counter.

At 300 s and a few packets per second this is tens of thousands of small records --
nothing at this scale. The raw per-packet table is written to ``results/raw/`` and is
never deleted, so a later analysis can ask a question this module does not answer yet.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from meshsim.traffic import DATA_SIZE_BYTES, PacketOutcome
from meshsim.protocol import OGM_SIZE_BYTES

# PDR is reported in buckets of this many seconds; one point per bucket in the plot.
DEFAULT_BUCKET_S = 5.0

# "Recovered" = PDR back to this share of the pre-fault level (project plan: 95%).
RECOVERY_THRESHOLD = 0.95

# ...and it must hold for this many consecutive buckets, so that one noisy bucket cannot
# declare recovery. See the amendment in docs/preregistration.md §9 (2026-11-12).
SUSTAINED_BUCKETS = 2


@dataclass
class MetricsCollector:
    """Accumulates per-packet outcomes and control-plane overhead for one run."""

    packets: list[PacketOutcome] = field(default_factory=list)
    ogm_transmissions: int = 0

    # --- recording ---------------------------------------------------------------

    def record_packet(self, outcome: PacketOutcome) -> None:
        self.packets.append(outcome)

    def record_ogm(self, count: int = 1) -> None:
        """One OGM *broadcast*; it is a single transmission whatever the neighbour count."""
        self.ogm_transmissions += count

    # --- aggregate results -------------------------------------------------------

    def packets_sent(self) -> int:
        return len(self.packets)

    def packets_delivered(self) -> int:
        return sum(1 for p in self.packets if p.delivered)

    def pdr(self, start_s: float | None = None, end_s: float | None = None) -> float:
        """Packet delivery ratio, optionally restricted to a time interval.

        Returns 0.0 when nothing was sent in the interval, which is the conservative
        reading: no delivery happened.
        """
        window = self._in_window(start_s, end_s)
        if not window:
            return 0.0
        return sum(1 for p in window if p.delivered) / len(window)

    def mean_delay_s(self) -> float:
        """Mean end-to-end delay over *delivered* packets only."""
        delivered = [p.delay_s for p in self.packets if p.delivered]
        return sum(delivered) / len(delivered) if delivered else 0.0

    def control_overhead_bytes(self) -> int:
        """Total OGM bytes put on the air (RQ4: the cost of a shorter OGM interval)."""
        return self.ogm_transmissions * OGM_SIZE_BYTES

    def overhead_ratio(self) -> float:
        """Control bytes as a share of all bytes sent; 0.0 if nothing was sent."""
        data_bytes = self.packets_sent() * DATA_SIZE_BYTES
        total = data_bytes + self.control_overhead_bytes()
        return self.control_overhead_bytes() / total if total else 0.0

    def drop_reasons(self) -> dict[str, int]:
        """How many packets died of each cause -- the ground truth a diagnosis is scored against."""
        counts: dict[str, int] = {}
        for packet in self.packets:
            if not packet.delivered and packet.drop_reason is not None:
                counts[packet.drop_reason] = counts.get(packet.drop_reason, 0) + 1
        return counts

    def pdr_by_source(self) -> dict[str, float]:
        """PDR per sending node: shows *which* nodes a fault actually affected."""
        by_source: dict[str, list[PacketOutcome]] = {}
        for packet in self.packets:
            by_source.setdefault(packet.source, []).append(packet)
        return {
            source: sum(1 for p in items if p.delivered) / len(items)
            for source, items in by_source.items()
        }

    # --- time series -------------------------------------------------------------

    def pdr_series(self, bucket_s: float = DEFAULT_BUCKET_S) -> list[tuple[float, float]]:
        """PDR per time bucket as ``(bucket_start_s, pdr)``, for the PDR-over-time plot.

        Buckets with no packets are omitted rather than reported as 0.0, so a gap in
        the plot means "nothing was sent", not "nothing arrived".
        """
        buckets: dict[int, list[PacketOutcome]] = {}
        for packet in self.packets:
            buckets.setdefault(int(packet.sent_at // bucket_s), []).append(packet)
        return [
            (index * bucket_s, sum(1 for p in items if p.delivered) / len(items))
            for index, items in sorted(buckets.items())
        ]

    def recovery_time_s(
        self,
        fault_time_s: float,
        *,
        bucket_s: float = DEFAULT_BUCKET_S,
        threshold: float = RECOVERY_THRESHOLD,
        sustained_buckets: int = SUSTAINED_BUCKETS,
    ) -> float | None:
        """Seconds from the fault until PDR is back to ``threshold`` of its pre-fault level.

        Recovery must be **sustained**: ``sustained_buckets`` consecutive buckets have
        to reach the target, and the reported time is the start of the first of them.
        A single bucket is not enough, because bucket-to-bucket noise crosses the
        threshold by chance -- measured on S4, where one lucky bucket declared the
        mesh "recovered" 15 s after a blackhole started, while the attacker was still
        dropping every packet routed through it. Routing alone can never recover from
        a blackhole, so any definition that says otherwise is measuring noise.

        Returns None if recovery never happens within the run, which must stay
        distinguishable from "recovered instantly" -- hence None and not 0.0 or a
        large sentinel. The baseline is the PDR *before* the fault, not 1.0, because a
        healthy mesh already loses a little to base loss (A5).
        """
        baseline = self.pdr(end_s=fault_time_s)
        if baseline <= 0.0:
            return None
        target = baseline * threshold
        after_fault = [
            (start, value)
            for start, value in self.pdr_series(bucket_s)
            if start >= fault_time_s
        ]
        run = 0
        for index, (bucket_start, value) in enumerate(after_fault):
            if value < target:
                run = 0
                continue
            run += 1
            if run >= sustained_buckets:
                first = after_fault[index - sustained_buckets + 1][0]
                return first - fault_time_s
        return None

    # --- persistence -------------------------------------------------------------

    def write_packet_csv(self, path: str | Path) -> Path:
        """Write the raw per-packet table. Never overwritten by the runner later."""
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(
                [
                    "sent_at_s",
                    "source",
                    "destination",
                    "delivered",
                    "hops",
                    "delay_s",
                    "drop_reason",
                    "dropped_at",
                ]
            )
            for p in self.packets:
                writer.writerow(
                    [
                        f"{p.sent_at:.3f}",
                        p.source,
                        p.destination,
                        int(p.delivered),
                        p.hops,
                        f"{p.delay_s:.4f}",
                        p.drop_reason or "",
                        p.dropped_at or "",
                    ]
                )
        return destination

    def summary(self, fault_time_s: float | None = None) -> dict[str, object]:
        """One flat dict per run -- the row that goes into the results table."""
        row: dict[str, object] = {
            "packets_sent": self.packets_sent(),
            "packets_delivered": self.packets_delivered(),
            "pdr": round(self.pdr(), 4),
            "mean_delay_s": round(self.mean_delay_s(), 4),
            "ogm_transmissions": self.ogm_transmissions,
            "control_overhead_bytes": self.control_overhead_bytes(),
            "overhead_ratio": round(self.overhead_ratio(), 4),
        }
        if fault_time_s is not None:
            row["pdr_before_fault"] = round(self.pdr(end_s=fault_time_s), 4)
            row["pdr_after_fault"] = round(self.pdr(start_s=fault_time_s), 4)
            recovery = self.recovery_time_s(fault_time_s)
            row["recovery_time_s"] = "" if recovery is None else round(recovery, 2)
        return row

    # --- internals ---------------------------------------------------------------

    def _in_window(
        self, start_s: float | None, end_s: float | None
    ) -> list[PacketOutcome]:
        return [
            p
            for p in self.packets
            if (start_s is None or p.sent_at >= start_s)
            and (end_s is None or p.sent_at < end_s)
        ]
