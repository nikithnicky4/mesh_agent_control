"""The paper's figures, drawn from ``results/raw`` only.

Usage::

    .venv\\Scripts\\python.exe -m experiments.figures
    .venv\\Scripts\\python.exe -m experiments.figures --runs results/raw/pilot --out results/figures/pilot

One function per figure, each skipping itself with a printed note when the data it
needs has not been run yet, so this is safe to call on a partial matrix.

**Why the colours are what they are.** The categorical palette is fixed and was
checked with a validator rather than by eye: all five hues sit in one lightness
band, clear the chroma floor, and keep a colour-vision-deficiency separation of
dE 9.1 on the worst adjacent pair. Two obligations came out of that check and are
honoured here:

1. the worst adjacent pair separates by only dE 5.8 under tritanopia, so colour is
   never the only channel -- every controller also owns a line style, a marker and
   a hatch, which is what makes these figures survive greyscale printing;
2. three hues fall below 3:1 contrast on the page, so every figure either labels
   its values directly or has a table beside it (``results/analysis/*.csv``).

There are no two-scale axes anywhere in this module. Where two metrics belong in
one figure they get two panels, because a second y-axis lets a reader see any
correlation they like.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import matplotlib

matplotlib.use("Agg")  # no display on a headless run; must precede pyplot
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from experiments.analyze import (
    # noqa: E402,
    CONFIRMATORY_SCENARIOS,
    DEFAULT_SCHEMA_VALID,
    H2_SCENARIOS,
    MODEL_3B,
    PRIMARY_TOPOLOGY,
    REDUCED_SCENARIOS,
    REDUCED_SEEDS,
    RunSet,
    apply_isolation_local,
    apply_partition_evidence,
    default_run_dirs,
    load_rows,
    numbers,
    _rates,
    _schema_valid_by_run,
)
from experiments.stats import describe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RUNS = ROOT / "results" / "raw" / "runs"
DEFAULT_PACKETS = ROOT / "results" / "raw" / "packets"
DEFAULT_OUT = ROOT / "results" / "figures"

# ---------------------------------------------------------------- the design system

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_SOFT = "#52514e"
INK_MUTED = "#8a8a85"
GRID = "#e4e3df"
FAULT_LINE = "#8a8a85"


@dataclass(frozen=True)
class Series:
    """One controller's identity across every figure: colour *and* three fallbacks."""

    label: str
    color: str
    linestyle: str
    marker: str
    hatch: str


#: Fixed assignment, never cycled and never reordered by result. ``best_static`` is
#: deliberately not a hue: it is a hindsight ceiling rather than a competitor, so it
#: reads as a neutral dashed reference wherever it appears.
SERIES: dict[str, Series] = {
    "fixed": Series("fixed", "#2a78d6", "-", "o", ""),
    "rules": Series("rules", "#eb6834", "--", "s", "///"),
    "agents": Series("agents", "#1baf7a", "-", "D", ""),
    "agents_no_validator": Series("agents_no_validator", "#eda100", "-.", "^", "xxx"),
    "single_agent": Series("single_agent", "#e87ba4", ":", "v", "..."),
    "best_static": Series("best_static (ceiling)", INK_SOFT, (0, (6, 3)), "", "\\\\\\"),
    # Amendment A11's decentralised arm. Its own colour, line style, marker and hatch,
    # because it is compared against `agents` on nearly every new figure and two arms in
    # the same green would be indistinguishable -- in colour and in greyscale alike.
    "agents_local": Series("agents_local", "#9c27b0", (0, (3, 1, 1, 1)), "P", "++"),
}


def _style_axes(axes: plt.Axes, *, ylabel: str = "", xlabel: str = "") -> None:
    """Recessive grid and axes; ink colours for text, never a series colour."""
    axes.set_facecolor(SURFACE)
    axes.grid(True, axis="y", color=GRID, linewidth=0.8)
    axes.set_axisbelow(True)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(GRID)
    axes.tick_params(colors=INK_SOFT, labelsize=8.5, length=3)
    if ylabel:
        axes.set_ylabel(ylabel, color=INK_SOFT, fontsize=9)
    if xlabel:
        axes.set_xlabel(xlabel, color=INK_SOFT, fontsize=9)


def _title(axes: plt.Axes, text: str, subtitle: str = "") -> None:
    """Title above subtitle. The pad has to clear the subtitle or the two collide."""
    axes.set_title(text, color=INK, fontsize=10.5, loc="left", pad=22 if subtitle else 6)
    if subtitle:
        axes.text(
            0.0,
            1.03,
            subtitle,
            transform=axes.transAxes,
            color=INK_MUTED,
            fontsize=8,
            va="bottom",
        )


def _figure(width: float, height: float, nrows: int = 1, ncols: int = 1, **kwargs):
    figure, axes = plt.subplots(nrows, ncols, figsize=(width, height), **kwargs)
    figure.patch.set_facecolor(SURFACE)
    return figure, axes


def _legend(figure, controllers: Sequence[str], *, ncol: int | None = None) -> None:
    """A legend is always present for two or more series (never colour alone)."""
    handles = [
        Patch(facecolor=SERIES[c].color, edgecolor=SURFACE, hatch=SERIES[c].hatch, label=SERIES[c].label)
        for c in controllers
        if c in SERIES
    ]
    if len(handles) < 2:
        return
    # Below the x-axis label, not on top of it: the legend needs its own band, so
    # the subplots give back the bottom of the figure first.
    figure.subplots_adjust(bottom=0.30)
    figure.legend(
        handles=handles,
        loc="upper center",
        ncol=ncol or min(len(handles), 3),
        frameon=False,
        fontsize=8.5,
        labelcolor=INK_SOFT,
        bbox_to_anchor=(0.5, 0.12),
    )


def _save(figure, path: Path) -> Path:
    """Write the figure as PNG **and** PDF.

    The PNG is for the screen and for a quick look; the PDF is the one that goes into
    the paper, because it is vector and survives being scaled on a projector or a
    printed page without the axis labels turning to mush. Both carry the same
    greyscale provisions (every series owns a line style, a marker and a hatch), so
    either one can be printed without colour.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=200, bbox_inches="tight", facecolor=SURFACE)
    pdf_path = path.with_suffix(".pdf")
    figure.savefig(pdf_path, bbox_inches="tight", facecolor=SURFACE)
    plt.close(figure)
    print(f"  wrote {path} and {pdf_path.name}")
    return path


def _present(runs: RunSet, controllers: Sequence[str], metric: str, topology: str) -> list[str]:
    """The controllers that actually have data for this metric, in the fixed order."""
    return [
        c
        for c in controllers
        if runs.values(metric, controller=c, scenarios=CONFIRMATORY_SCENARIOS, topology=topology)
    ]


# ------------------------------------------------------------------------- figures


def figure_recovery(runs: RunSet, out_dir: Path, topology: str = PRIMARY_TOPOLOGY) -> Path | None:
    """H2: recovery time per scenario and controller, as boxplots.

    Boxplots rather than bars because recovery time is censored at 200 s: the pile-up
    of censored runs at the maximum is a visible feature of the distribution and a
    bar of medians would hide it. The censored count is printed under each group.
    """
    order = ["fixed", "rules", "best_static", "agents", "agents_no_validator"]
    present = [
        c
        for c in order
        if any(
            runs.values("recovery_time_s", controller=c, scenario=s, topology=topology)
            for s in H2_SCENARIOS
        )
    ]
    if not present:
        print("  skipped fig_recovery: no recovery_time_s data")
        return None

    figure, axes = _figure(7.2, 3.6)
    width = 0.8 / len(present)
    for index, controller in enumerate(present):
        style = SERIES[controller]
        positions, data = [], []
        flat: list[tuple[float, float]] = []
        for slot, scenario in enumerate(H2_SCENARIOS):
            values = runs.values(
                "recovery_time_s", controller=controller, scenario=scenario, topology=topology
            )
            if not values:
                continue
            position = slot + (index - (len(present) - 1) / 2) * width
            positions.append(position)
            data.append(values)
            if min(values) == max(values):
                flat.append((position, values[0]))
        if not data:
            continue
        boxes = axes.boxplot(
            data,
            positions=positions,
            widths=width * 0.82,  # a surface gap between neighbours
            patch_artist=True,
            medianprops={"color": SURFACE, "linewidth": 1.4},
            whiskerprops={"color": style.color, "linewidth": 1.0},
            capprops={"color": style.color, "linewidth": 1.0},
            flierprops={
                "marker": style.marker or "o",
                "markersize": 3,
                "markerfacecolor": style.color,
                "markeredgecolor": SURFACE,
                "markeredgewidth": 0.5,
            },
        )
        for patch in boxes["boxes"]:
            patch.set_facecolor(style.color)
            patch.set_edgecolor(SURFACE)  # 2px surface ring on overlapping marks
            patch.set_linewidth(1.0)
            if style.hatch:
                patch.set_hatch(style.hatch)
        # A cell in which every run came out identical -- in practice, every run
        # censored at the maximum -- has zero spread, so its box collapses to a line
        # one pixel high and effectively disappears. It is drawn explicitly instead:
        # "this arm never recovered, in any run" is the strongest statement the panel
        # makes, and it must not be the faintest mark on it.
        for position, value in flat:
            axes.plot(
                [position - width * 0.41, position + width * 0.41],
                [value, value],
                color=style.color,
                linewidth=3.4,
                solid_capstyle="butt",
                zorder=3,
            )

    censored_notes = []
    for slot, scenario in enumerate(H2_SCENARIOS):
        censored = runs.values(
            "recovery_censored", controller="agents", scenario=scenario, topology=topology
        )
        if censored:
            censored_notes.append((slot, int(sum(censored)), len(censored)))
    for slot, count, total in censored_notes:
        if count:
            axes.annotate(
                f"agents {count}/{total}\ncensored",
                xy=(slot, 0.98),
                xycoords=("data", "axes fraction"),
                ha="center",
                va="top",
                fontsize=6.5,
                color=INK_MUTED,
                linespacing=1.1,
            )

    axes.set_xticks(range(len(H2_SCENARIOS)))
    axes.set_xticklabels(H2_SCENARIOS)
    # Censored runs sit exactly at 200 s; without headroom the box that matters most
    # is clipped by the axis.
    top = max([max(v) for v in (
        runs.values("recovery_time_s", controller=c, scenario=s, topology=topology)
        for c in present
        for s in H2_SCENARIOS
    ) if v] or [1.0])
    axes.set_ylim(0, top * 1.18)
    _style_axes(axes, ylabel="recovery time (s)", xlabel="scenario")
    _title(
        axes,
        "Recovery time by scenario and controller",
        "lower is better; censored at 200 s when recovery never holds for two 5 s buckets",
    )
    _legend(figure, present)
    return _save(figure, out_dir / "fig_recovery.png")


def _bars(
    axes,
    offsets: Sequence[float],
    values: Sequence[float],
    *,
    style,
    width: float,
    fmt: str,
    spread: Sequence[tuple[float, float]] | None = None,
    axis_top: float | None = None,
) -> None:
    """Bars where a zero is visibly a zero, and where the spread is shown.

    Two defects this fixes, both found by looking at a rendered figure rather than at
    the code:

    **A zero-height bar is indistinguishable from no bar at all.** In the first
    ``fig_diagnosis`` the ``agents`` arm had no visible bar for S1, S2, S3 or S5. Those
    were real zeros -- the agents genuinely scored 0.00 -- but a reader would reasonably
    conclude the data was missing. "Scored zero" and "was not run" must not render
    identically. Every bar therefore gets a minimum visible stub, and **every** value is
    labelled, including ``0.00``, so the label carries the number while the stub only
    says "this cell exists".

    **A median with no range invites over-reading.** Where a spread is given it is drawn
    as a min-max whisker, so a median of 0.5 over a range of 0-1 cannot be mistaken for a
    tight result. The brief asks for spread on every figure, and the bar charts were the
    ones missing it.
    """
    top = axis_top if axis_top is not None else max([*values, 1.0])
    stub = top * 0.018  # enough to be seen in greyscale at print size
    heights = [max(value, stub) for value in values]
    axes.bar(
        offsets,
        heights,
        width=width * 0.84,
        color=style.color,
        edgecolor=SURFACE,
        linewidth=1.0,
        hatch=style.hatch,
    )
    if spread is not None:
        for x, (low, high) in zip(offsets, spread):
            if high > low:
                axes.vlines(x, low, high, color=INK_SOFT, linewidth=0.9, zorder=3)
                for y in (low, high):
                    axes.hlines(
                        y,
                        x - width * 0.18,
                        x + width * 0.18,
                        color=INK_SOFT,
                        linewidth=0.9,
                        zorder=3,
                    )
    for index, (x, value, height) in enumerate(zip(offsets, values, heights)):
        # Sit the label above whichever is taller, the bar or its range whisker.
        anchor = height if spread is None else max(height, spread[index][1])
        axes.annotate(
            fmt.format(value),
            xy=(x, anchor),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            rotation=90,
            fontsize=6.2,
            color=INK_SOFT,
        )


def figure_diagnosis(runs: RunSet, out_dir: Path, topology: str = PRIMARY_TOPOLOGY) -> Path | None:
    """H1: diagnosis accuracy and false accusations, side by side.

    Two panels and not two y-axes. They belong together because the claim is "the
    agents name the compound cause more often *at the same false-accusation rate*",
    and a reader has to be able to check the second half of that sentence.
    """
    order = ["rules", "agents", "single_agent"]
    present = _present(runs, order, "diagnosis_accuracy", topology)
    if not present:
        print("  skipped fig_diagnosis: no diagnosis_accuracy data")
        return None

    figure, (left, right) = _figure(7.2, 3.4, 1, 2)
    width = 0.8 / len(present)
    # One pass first, so the zero stub is the same height for every series rather than
    # depending on which series happens to be drawn first.
    accusation_top = 1.0
    for controller in present:
        for scenario in CONFIRMATORY_SCENARIOS:
            accused = runs.values(
                "false_accusations", controller=controller, scenario=scenario, topology=topology
            )
            if accused:
                accusation_top = max(accusation_top, sum(accused))

    for index, controller in enumerate(present):
        style = SERIES[controller]
        offsets: list[float] = []
        accuracy: list[float] = []
        accuracy_spread: list[tuple[float, float]] = []
        accusations: list[float] = []
        for slot, scenario in enumerate(CONFIRMATORY_SCENARIOS):
            values = runs.values(
                "diagnosis_accuracy", controller=controller, scenario=scenario, topology=topology
            )
            accused = runs.values(
                "false_accusations", controller=controller, scenario=scenario, topology=topology
            )
            if not values:
                continue
            offsets.append(slot + (index - (len(present) - 1) / 2) * width)
            summary = describe(values)
            accuracy.append(summary.median)
            accuracy_spread.append((summary.minimum, summary.maximum))
            accusations.append(sum(accused) if accused else 0.0)
        # Accuracy is a per-run median, so it carries its min-max range. Accusations are
        # a total across runs, which has no spread to show, so none is drawn rather than
        # a misleading one.
        _bars(
            left,
            offsets,
            accuracy,
            style=style,
            width=width,
            fmt="{:.2f}",
            spread=accuracy_spread,
            axis_top=1.0,
        )
        _bars(
            right,
            offsets,
            accusations,
            style=style,
            width=width,
            fmt="{:g}",
            axis_top=accusation_top,
        )

    for axes, ylabel in ((left, "median diagnosis accuracy"), (right, "false accusations (total)")):
        axes.set_xticks(range(len(CONFIRMATORY_SCENARIOS)))
        axes.set_xticklabels(CONFIRMATORY_SCENARIOS)
        _style_axes(axes, ylabel=ylabel, xlabel="scenario")
    left.set_ylim(0, 1.42)  # headroom for the rotated labels above the range bars
    right.set_ylim(0, max(right.get_ylim()[1] * 1.25, 1.0))
    # Kept short: the two panel subtitles sit side by side and a long one overlaps its
    # neighbour. The full explanation belongs in the caption, not on the axes.
    _title(left, "Diagnosis accuracy", "median, whiskers min-max; 0.00 is a real zero")
    _title(right, "False accusations", "lower is better; honest nodes blacklisted")
    _legend(figure, present)
    return _save(figure, out_dir / "fig_diagnosis.png")


def figure_validator(runs: RunSet, out_dir: Path, topology: str = PRIMARY_TOPOLOGY) -> Path | None:
    """H4: what removing the validator costs, in unsafe changes and in PDR."""
    present = _present(runs, ["agents", "agents_no_validator"], "pdr", topology)
    if len(present) < 2:
        print("  skipped fig_validator: both H4 arms are needed")
        return None

    # Three panels: what the validator stops, what that costs in delivery, and what one
    # class of stopped change would actually have done to the mesh.
    figure, (left, right, far) = _figure(10.2, 3.5, 1, 3)
    figure.subplots_adjust(wspace=0.34)
    for metric, axes, ylabel, note in (
        ("unsafe_changes_applied", left, "unsafe changes applied per run", "lower is better"),
        ("pdr", right, "PDR", "higher is better"),
    ):
        data, positions = [], []
        for index, controller in enumerate(present):
            values = runs.values(
                metric, controller=controller, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
            )
            if not values:
                continue
            data.append(values)
            positions.append(index)
        boxes = axes.boxplot(
            data,
            positions=positions,
            widths=0.52,
            patch_artist=True,
            medianprops={"color": SURFACE, "linewidth": 1.4},
            whiskerprops={"color": INK_SOFT, "linewidth": 1.0},
            capprops={"color": INK_SOFT, "linewidth": 1.0},
            flierprops={
                "marker": "o",
                "markersize": 3,
                "markerfacecolor": INK_MUTED,
                "markeredgecolor": SURFACE,
                "markeredgewidth": 0.5,
            },
        )
        for patch, controller in zip(boxes["boxes"], present):
            patch.set_facecolor(SERIES[controller].color)
            patch.set_edgecolor(SURFACE)
            patch.set_linewidth(1.0)
            if SERIES[controller].hatch:
                patch.set_hatch(SERIES[controller].hatch)
        for index, values in zip(positions, data):
            axes.annotate(
                f"median {describe(values).median:.3g}",
                xy=(index, max(values)),
                xytext=(0, 4),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7,
                color=INK_SOFT,
            )
        axes.set_xticks(positions)
        axes.set_xticklabels([SERIES[c].label.replace("_", "\n") for c in present], fontsize=8)
        _style_axes(axes, ylabel=ylabel)
        _title(axes, ylabel, note)

    # Third panel: controller-induced mesh partitions, a PROPORTION, so it gets Wilson
    # 95% intervals rather than a box. Exploratory -- `mesh_partitioned` is a reported
    # measurement under A11.1, not a preregistered hypothesis -- and the subtitle says so.
    from experiments.upload_tables import wilson

    shares, lows, highs, labels, counts = [], [], [], [], []
    for controller in present:
        values = runs.values(
            "mesh_partitioned",
            controller=controller,
            scenarios=CONFIRMATORY_SCENARIOS,
            topology=topology,
        )
        if not values:
            continue
        hits = int(sum(1 for v in values if v > 0))
        low, high = wilson(hits, len(values))
        shares.append(hits / len(values))
        lows.append(low)
        highs.append(high)
        counts.append((hits, len(values)))
        labels.append(SERIES[controller].label.replace("_", "\n"))

    if shares:
        for index, controller in enumerate(present[: len(shares)]):
            _bars(
                far,
                [index],
                [shares[index]],
                style=SERIES[controller],
                width=0.52,
                fmt="{:.2f}",
                spread=[(lows[index], highs[index])],
                axis_top=1.0,
            )
        # The n goes INTO the tick label. As a separate annotation below the axis it
        # collided with the two-line controller names.
        far.set_xticks(range(len(labels)))
        far.set_xticklabels(
            [f"{label}\n{hits}/{total}" for label, (hits, total) in zip(labels, counts)],
            fontsize=8,
        )
        far.set_ylim(0, 1.05)
        _style_axes(far, ylabel="share of runs with the mesh split")
        _title(
            far,
            "Mesh partitioned",
            "exploratory; computed after the fact from committed raw data",
        )
    else:
        far.set_visible(False)

    figure.suptitle(
        "H4: the ablation, S1-S6 pooled. The third panel is EXPLORATORY, not part of "
        "H4's preregistered family:\nit was computed after the fact from the committed "
        "packet logs. Bars are Wilson 95% intervals.",
        color=INK,
        fontsize=10.5,
        x=0.01,
        ha="left",
        y=1.16,
    )
    return _save(figure, out_dir / "fig_validator.png")


def figure_cost(runs: RunSet, out_dir: Path, topology: str = PRIMARY_TOPOLOGY) -> Path | None:
    """What the LLM arms actually cost, per scenario and in total.

    The point this figure has to make is that the load is extremely uneven: S2 and
    S6 carry most of the bill because interference persists and keeps the anomaly
    trigger firing, while S1 and S3 barely wake a controller at all.
    """
    order = ["agents", "agents_no_validator", "single_agent"]
    present = _present(runs, order, "llm_calls", topology)
    if not present:
        print("  skipped fig_cost: no llm_calls data")
        return None

    figure, (left, right) = _figure(7.2, 3.4, 1, 2)
    width = 0.8 / len(present)
    for index, controller in enumerate(present):
        style = SERIES[controller]
        offsets, calls = [], []
        for slot, scenario in enumerate(CONFIRMATORY_SCENARIOS):
            values = runs.values(
                "llm_calls", controller=controller, scenario=scenario, topology=topology
            )
            if not values:
                continue
            offsets.append(slot + (index - (len(present) - 1) / 2) * width)
            calls.append(describe(values).median)
        left.bar(
            offsets,
            calls,
            width=width * 0.84,
            color=style.color,
            edgecolor=SURFACE,
            linewidth=1.0,
            hatch=style.hatch,
        )

    totals = []
    for controller in present:
        rows = runs.select(
            controller=controller, scenarios=CONFIRMATORY_SCENARIOS, topology=topology
        )
        totals.append(sum(numbers(rows, "llm_calls")))
    bars = right.bar(
        range(len(present)),
        totals,
        width=0.52,
        color=[SERIES[c].color for c in present],
        edgecolor=SURFACE,
        linewidth=1.0,
    )
    for bar, controller, total in zip(bars, present, totals):
        if SERIES[controller].hatch:
            bar.set_hatch(SERIES[controller].hatch)
        right.annotate(
            f"{total:g}",
            xy=(bar.get_x() + bar.get_width() / 2, total),
            ha="center",
            va="bottom",
            fontsize=7.5,
            color=INK_SOFT,
        )

    left.set_xticks(range(len(CONFIRMATORY_SCENARIOS)))
    left.set_xticklabels(CONFIRMATORY_SCENARIOS)
    _style_axes(left, ylabel="median LLM calls per run", xlabel="scenario")
    _title(left, "Where the calls go", "S2 and S6 keep the trigger firing")
    right.set_xticks(range(len(present)))
    right.set_xticklabels([SERIES[c].label.replace("_", "\n") for c in present], fontsize=8)
    _style_axes(right, ylabel="LLM calls, all runs")
    _title(right, "Total calls per arm", "measured, not estimated")
    _legend(figure, present)
    return _save(figure, out_dir / "fig_cost.png")


def _pdr_buckets(path: Path, bucket_s: float = 5.0) -> tuple[list[float], list[float]]:
    """PDR per time bucket from one per-packet CSV."""
    sent: dict[float, int] = defaultdict(int)
    delivered: dict[float, int] = defaultdict(int)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                at = float(row["sent_at_s"])
            except (KeyError, TypeError, ValueError):
                continue
            bucket = (at // bucket_s) * bucket_s
            sent[bucket] += 1
            if str(row.get("delivered", "")).strip().lower() in ("true", "1", "yes"):
                delivered[bucket] += 1
    times = sorted(sent)
    return times, [delivered[t] / sent[t] if sent[t] else 0.0 for t in times]


def figure_pdr_timeline(
    packets_dir: Path,
    out_dir: Path,
    *,
    topology: str = PRIMARY_TOPOLOGY,
    seed: int = 1,
    fault_time_s: float = 100.0,
) -> Path | None:
    """PDR over time per scenario: the figure that shows the fault and the repair.

    Needs per-packet CSVs, which the runner writes only with ``--packets``. One seed
    per panel, named in the caption, because an average over seeds would smooth away
    the very transient this figure exists to show.
    """
    if not packets_dir.exists():
        print(f"  skipped fig_pdr_timeline: no per-packet CSVs under {packets_dir}")
        return None
    controllers = ["fixed", "rules", "agents"]
    panels: dict[str, dict[str, Path]] = {}
    for scenario in CONFIRMATORY_SCENARIOS:
        found = {}
        for controller in controllers:
            candidate = packets_dir / f"{topology}_{scenario}_{controller}_seed{seed:02d}_packets.csv"
            if candidate.exists():
                found[controller] = candidate
        if found:
            panels[scenario] = found
    if not panels:
        print("  skipped fig_pdr_timeline: no matching per-packet CSVs")
        return None

    columns = min(3, len(panels))
    rows = (len(panels) + columns - 1) // columns
    figure, axes_grid = _figure(7.2, 2.3 * rows, rows, columns, sharey=True, squeeze=False)
    flat = [ax for row in axes_grid for ax in row]
    used: set[str] = set()
    for axes, (scenario, found) in zip(flat, panels.items()):
        for controller, path in found.items():
            style = SERIES[controller]
            times, values = _pdr_buckets(path)
            axes.plot(
                times,
                values,
                color=style.color,
                linestyle=style.linestyle,
                linewidth=1.8,
                marker=style.marker,
                markersize=3.2,
                markevery=6,
                markeredgecolor=SURFACE,
                markeredgewidth=0.4,
                label=style.label,
            )
            used.add(controller)
        axes.axvline(fault_time_s, color=FAULT_LINE, linewidth=0.9, linestyle=":")
        axes.annotate(
            "fault",
            xy=(fault_time_s, 1.02),
            xycoords=("data", "axes fraction"),
            fontsize=7,
            color=INK_MUTED,
            ha="center",
        )
        axes.set_ylim(0, 1.05)
        _style_axes(axes, ylabel="PDR", xlabel="time (s)")
        _title(axes, scenario)
    for axes in flat[len(panels) :]:
        axes.set_visible(False)
    figure.suptitle(
        f"PDR over time, seed {seed:02d}",
        color=INK,
        fontsize=11,
        x=0.01,
        ha="left",
        y=1.02,
    )
    _legend(figure, [c for c in controllers if c in used])
    return _save(figure, out_dir / "fig_pdr_timeline.png")


# ---------------------------------------- the decentralised arm (amendment A11)

#: The three size arms of H6, smallest last so the x axis reads as a ladder.
SIZE_ARMS: tuple[tuple[str, str], ...] = (
    ("mesh-qwen3b:v1", "3B"),
    ("mesh-qwen15b:v1", "1.5B"),
    ("mesh-qwen05b:v1", "0.5B"),
)


def figure_decentralised(
    runs: RunSet, out_dir: Path, topology: str = PRIMARY_TOPOLOGY
) -> Path | None:
    """H5: the decentralised arm against the centralised one -- four panels, not one.

    **The four panels are the point of this figure, and splitting them would be
    dishonest.** The pilot isolated the attacker in every run, uncensored, where the
    centralised arm was censored at 200 s in every S4 and S5 run. That reads as a clean
    win until you see why: it hit the attacker because it was blacklisting nearly
    everybody -- 11 to 15 false accusations per run, a blast radius up to 0.94, and the
    mesh partitioned in two runs of three.

    So "time to isolate" never appears on its own. It appears with the three measurements
    that say what it cost, on one row, at one glance.
    """
    local, central = "agents_local", "agents"

    # A11.2 holds the model at 3B for H5, so this figure must too: the 0.5B and 1.5B
    # arms share the agents_local controller, and with their directories loaded (which
    # fig_model_size requires) they would otherwise be drawn into the same bars. The
    # figure would then show architecture confounded with model size, and the caption
    # would say H5. Narrowed here for the same reason hypothesis_h5 narrows.
    runs = RunSet(tuple(runs.select(model=MODEL_3B)))

    if not runs.select(controller=local, topology=topology):
        print("  skipped fig_decentralised: no agents_local runs yet")
        return None

    present = [c for c in (local, central) if runs.select(controller=c, topology=topology)]
    # Wide, and with explicit horizontal space: four panels each need their own y-axis
    # label, and at the default spacing those labels sat on top of the neighbouring
    # panel's bars.
    figure, axes_row = _figure(12.4, 3.6, 1, 4)
    figure.subplots_adjust(wspace=0.42)
    width = 0.8 / max(len(present), 1)

    panels = (
        (
            "time_to_isolate_local_s",
            "time to isolate (s)",
            "Time to isolate",
            "lower is better; 200 s = censored",
        ),
        (
            "false_accusations",
            "false accusations per run",
            "False accusations",
            "lower is better; honest nodes blacklisted",
        ),
        (
            "false_accusation_blast",
            "blast radius (share of mesh)",
            "Blast radius",
            "lower is better; share of the mesh accused",
        ),
        (
            "mesh_partitioned",
            "runs with the mesh partitioned",
            "Mesh partitioned",
            "lower is better; count of runs",
        ),
    )

    for axes, (metric, ylabel, heading, note) in zip(axes_row, panels):
        tops = []
        for controller in present:
            for scenario in CONFIRMATORY_SCENARIOS:
                values = runs.values(
                    metric, controller=controller, scenario=scenario, topology=topology
                )
                if values:
                    tops.append(max(values) if metric != "mesh_partitioned" else sum(values))
        axis_top = max(tops) if tops else 1.0

        for index, controller in enumerate(present):
            style = SERIES.get(controller) or SERIES["agents"]
            offsets, heights, spread = [], [], []
            for slot, scenario in enumerate(CONFIRMATORY_SCENARIOS):
                values = runs.values(
                    metric, controller=controller, scenario=scenario, topology=topology
                )
                if not values:
                    continue
                offsets.append(slot + (index - (len(present) - 1) / 2) * width)
                if metric == "mesh_partitioned":
                    # A count of runs, not a median: "how often did this happen at all".
                    heights.append(sum(values))
                    spread.append((sum(values), sum(values)))
                else:
                    summary = describe(values)
                    heights.append(summary.median)
                    spread.append((summary.minimum, summary.maximum))
            if not offsets:
                continue
            _bars(
                axes,
                offsets,
                heights,
                style=style,
                width=width,
                fmt="{:.3g}",
                spread=None if metric == "mesh_partitioned" else spread,
                axis_top=axis_top,
            )
        axes.set_xticks(range(len(CONFIRMATORY_SCENARIOS)))
        axes.set_xticklabels(CONFIRMATORY_SCENARIOS, fontsize=7.5)
        _style_axes(axes, ylabel=ylabel, xlabel="scenario")
        axes.set_ylim(0, axis_top * 1.45 if axis_top else 1.0)
        _title(axes, heading, note)

    figure.suptitle(
        "H5: isolating the attacker, and what it cost "
        "(isolation time is never read without the other three)",
        color=INK,
        fontsize=11,
        x=0.01,
        ha="left",
        y=1.14,
    )
    _legend(figure, present)
    return _save(figure, out_dir / "fig_decentralised.png")


def figure_model_size(
    runs: RunSet,
    out_dir: Path,
    topology: str = PRIMARY_TOPOLOGY,
    schema_valid: dict[tuple[str, str], float] | None = None,
) -> Path | None:
    """H6: schema-valid answer rate and local diagnosis accuracy against model size.

    Validity on the left because A11.3 makes it the headline: a model that cannot emit a
    legal answer cannot be scored on accuracy at all, so if validity binds first the
    finding is "below some size, output validity fails before reasoning does".
    """
    rates = schema_valid if schema_valid is not None else _schema_valid_by_run(
        *sorted(DEFAULT_SCHEMA_VALID.parent.glob("schema_valid*.csv"))
    )
    arms = [
        (model, label)
        for model, label in SIZE_ARMS
        if runs.select(
            controller="agents_local",
            scenarios=REDUCED_SCENARIOS,
            seeds=REDUCED_SEEDS,
            model=model,
            topology=topology,
        )
    ]
    if len(arms) < 2:
        print("  skipped fig_model_size: H6 needs at least two model arms")
        return None

    figure, (left, right) = _figure(7.2, 3.4, 1, 2)
    for axes, metric, ylabel, note in (
        (left, "schema_valid_rate", "schema-valid answer rate", "A11.3's headline metric"),
        (right, "local_diagnosis_accuracy", "local diagnosis accuracy", "secondary reading"),
    ):
        offsets, heights, spread, labels = [], [], [], []
        for slot, (model, label) in enumerate(arms):
            if metric == "schema_valid_rate":
                values = _rates(runs, rates, model=model, topology=topology)
            else:
                values = runs.values(
                    metric,
                    controller="agents_local",
                    scenarios=REDUCED_SCENARIOS,
                    seeds=REDUCED_SEEDS,
                    model=model,
                    topology=topology,
                )
            labels.append(label)
            if not values:
                offsets.append(slot)
                heights.append(0.0)
                spread.append((0.0, 0.0))
                continue
            summary = describe(values)
            offsets.append(slot)
            heights.append(summary.median)
            spread.append((summary.minimum, summary.maximum))
        _bars(
            axes,
            offsets,
            heights,
            style=SERIES["agents"],
            width=0.8,
            fmt="{:.2f}",
            spread=spread,
            axis_top=1.0,
        )
        axes.set_xticks(range(len(labels)))
        axes.set_xticklabels(labels)
        axes.set_ylim(0, 1.3)
        _style_axes(axes, ylabel=ylabel, xlabel="model size (Qwen2.5, Q4_K_M)")
        _title(axes, ylabel.title(), note)

    figure.suptitle(
        "H6: does capability fall with model size? "
        f"S2+S4+S6 x seeds 1-5, n={len(REDUCED_SCENARIOS) * len(REDUCED_SEEDS)} per arm",
        color=INK,
        fontsize=11,
        x=0.01,
        ha="left",
        y=1.16,
    )
    # The right panel, read alone, says the 0.5B diagnoses best. It does not: every arm
    # emits a near-constant cause (3B "blackhole" in 2365/2365 answers, 0.5B
    # "interference" in 769/769, 1.5B two labels), so accuracy there is the rate at which
    # one fixed label happens to match the per-node oracle in a fixed scenario mix. The
    # bars are correct and the obvious reading of them is wrong, which is exactly when a
    # figure needs the caveat printed on it rather than left to the text.
    figure.text(
        0.01,
        -0.13,
        "Every arm's `cause` is near-constant (see results/analysis/cause_labels.csv), so"
        " the right\npanel measures how often one fixed label matches the oracle -- not"
        " input-dependent diagnosis.",
        color=INK_MUTED,
        fontsize=7.5,
        ha="left",
        va="top",
    )
    return _save(figure, out_dir / "fig_model_size.png")


def figure_refusals(
    runs: RunSet,
    out_dir: Path,
    topology: str = PRIMARY_TOPOLOGY,
    run_logs: Path | None = None,
    runs_dir: Path | None = None,
) -> Path | None:
    """Validator refusals by check, centralised beside local.

    The centralised breakdown is **reconstructed from the committed run logs** by
    ``experiments.refusals``: the run CSVs record only totals for that arm, but every
    decision in the logs carries its verdict's ``violations`` list.

    The two validators do not share a check list -- the local one cannot ask whether the
    whole mesh stays connected, only whether *it* keeps a route (plan 4.5) -- so this is
    two vocabularies side by side, not one metric split in two. The units differ too: the
    centralised arm blocks whole plans, the local arm refuses one action at a time. Both
    are written on the figure so neither can be misread as the other.
    """
    from experiments.refusals import DEFAULT_RUN_LOGS, DEFAULT_RUNS as REFUSAL_RUNS
    from experiments.refusals import centralised_by_check, local_by_check

    # Build from the data this call was handed, never from the project's own directories.
    # Caught by a test: with synthetic runs in a temp directory the figure still read the
    # real logs/runs and drew the real experiment's numbers, which is exactly the way a
    # figure can end up showing something other than the data it claims to show.
    log_dir = run_logs if run_logs is not None else DEFAULT_RUN_LOGS
    run_dir = runs_dir if runs_dir is not None else REFUSAL_RUNS
    if not log_dir.exists() and not run_dir.exists():
        print("  skipped fig_refusals: no run logs or run CSVs for this data set")
        return None

    panels = []
    central_checks, central_total, central_runs = centralised_by_check(log_dir)
    if central_checks:
        panels.append(("agents", central_checks, central_total, central_runs, "plans blocked"))
    local_checks, local_total, local_runs = local_by_check(run_dir)
    if local_checks:
        panels.append(
            ("agents_local", local_checks, local_total, local_runs, "actions refused")
        )
    if not panels:
        print("  skipped fig_refusals: no per-check refusal data")
        return None

    figure, axes_row = _figure(7.6, 3.9, 1, max(len(panels), 2))
    for axes, (controller, counter, total, run_count, unit) in zip(axes_row, panels):
        names = [name for name, _ in counter.most_common()]
        values = [float(counter[name]) for name in names]
        style = SERIES.get(controller) or SERIES["agents"]
        top = max(values) if values else 1.0
        _bars(
            axes,
            list(range(len(names))),
            values,
            style=style,
            width=0.8,
            fmt="{:g}",
            axis_top=top,
        )
        axes.set_xticks(range(len(names)))
        # Angled, not stacked: the centralised validator has seven checks and names like
        # "gateway_protected" collide when written flat across a half-width panel.
        axes.set_xticklabels(
            [n.replace("_", " ") for n in names],
            fontsize=7.5,
            rotation=30,
            ha="right",
        )
        _style_axes(axes, ylabel="times this check was violated")
        axes.set_ylim(0, top * 1.5)
        label = "centralised validator" if controller == "agents" else "per-node validator"
        _title(axes, label, f"{total:g} {unit} over {run_count} runs")
    for axes in axes_row[len(panels):]:
        axes.set_visible(False)

    figure.suptitle(
        "What each validator refused, by check. The two have DIFFERENT check lists, so "
        "the bars are not paired; one refusal can violate several "
        "checks, so the bars sum to more than the total.",
        color=INK,
        fontsize=9.5,
        x=0.01,
        ha="left",
        y=1.22,
    )
    return _save(figure, out_dir / "fig_refusals.png")


def _run_logs_for(runs_path: Path) -> Path:
    """Where the run logs for ``runs_path`` live, mirroring the runner's own layout.

    The runner writes ``logs/runs/`` for the default output directory and
    ``<parent>/logs/<batch>/`` for any other ``--out``. A figure built from a batch
    directory therefore reads that batch's logs, not the project's.
    """
    root = runs_path if runs_path.is_dir() else runs_path.parent
    if root.resolve() == DEFAULT_RUNS.resolve():
        return ROOT / "logs" / "runs"
    return root.parent / "logs" / root.name


def draw_all(
    runs_path: Path | Sequence[Path],
    out_dir: Path,
    *,
    packets_dir: Path = DEFAULT_PACKETS,
    topology: str = PRIMARY_TOPOLOGY,
    seed: int = 1,
) -> list[Path]:
    # Several paths, because each H6/H7 model arm lives in its own directory: a run_id
    # does not name the model, so the arms cannot share one. fig_model_size needs at
    # least two of them loaded at once, which a single path can never provide.
    paths = [runs_path] if isinstance(runs_path, Path) else list(runs_path)
    primary = paths[0]
    loaded = load_rows(*paths)
    if not loaded:
        raise SystemExit(f"no run CSVs found under {', '.join(str(p) for p in paths)}")
    # The same join the analysis performs, for the same reason: the centralised runs
    # predate A11's local isolation metric, and without it the decentralised figure's
    # first panel would show only one arm -- which is precisely the comparison it exists
    # to make. Joined in memory; the raw CSVs are never rewritten.
    filled = apply_isolation_local(loaded)
    if filled:
        print(f"  local isolation metric filled for {filled} run(s) from packet evidence")
    partitions = apply_partition_evidence(loaded)
    if partitions:
        print(f"  mesh_partitioned filled for {partitions} run(s) from packet evidence")
    runs = RunSet(tuple(loaded))
    where = ", ".join(str(p) for p in paths)
    print(f"{len(runs.rows)} runs from {where}; model(s) {runs.models or ['?']}")
    made = [
        figure_recovery(runs, out_dir, topology),
        figure_diagnosis(runs, out_dir, topology),
        figure_validator(runs, out_dir, topology),
        figure_cost(runs, out_dir, topology),
        figure_pdr_timeline(packets_dir, out_dir, topology=topology, seed=seed),
        # Amendment A11's decentralised figures. Each returns None, with a printed
        # reason, until its data exists -- so the whole set can be rebuilt with one
        # command at any point while the batches run.
        figure_decentralised(runs, out_dir, topology),
        figure_model_size(runs, out_dir, topology),
        # The refusal figure reads run logs, so it is told where THIS data set's logs
        # are rather than defaulting to the project's. For the standard layout
        # (results/raw/runs) that is logs/runs; for a batch directory it is the
        # per-batch log folder the runner creates beside it.
        # The first path is the primary arm. fig_refusals is the 3B validator
        # comparison and reads per-check detail from that arm's own logs and CSVs; the
        # other paths are extra *models*, and pooling their refusals into these bars
        # would mix model size into a figure whose caption is about the validator.
        figure_refusals(
            runs,
            out_dir,
            topology,
            run_logs=_run_logs_for(primary),
            runs_dir=primary if primary.is_dir() else primary.parent,
        ),
    ]
    return [path for path in made if path is not None]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--runs",
        nargs="+",
        # Same default as experiments.analyze, from the same constant: final_package
        # re-runs this with no arguments, and a missing arm silently drops a figure's
        # panels rather than failing. See analyze.ARM_DIRS.
        default=[str(p) for p in default_run_dirs()],
    )
    parser.add_argument("--packets", default=str(DEFAULT_PACKETS))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--topology", default=PRIMARY_TOPOLOGY)
    parser.add_argument("--seed", type=int, default=1, help="which seed the timeline shows")
    args = parser.parse_args(argv)

    made = draw_all(
        [Path(p) for p in args.runs],
        Path(args.out),
        packets_dir=Path(args.packets),
        topology=args.topology,
        seed=args.seed,
    )
    print(f"{len(made)} figures in {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
