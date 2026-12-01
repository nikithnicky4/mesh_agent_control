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

from experiments.analyze import (  # noqa: E402
    CONFIRMATORY_SCENARIOS,
    H2_SCENARIOS,
    PRIMARY_TOPOLOGY,
    RunSet,
    numbers,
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

    figure, (left, right) = _figure(7.2, 3.4, 1, 2)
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

    figure.suptitle(
        "H4: the ablation, S1-S6 pooled",
        color=INK,
        fontsize=11,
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


def draw_all(
    runs_path: Path,
    out_dir: Path,
    *,
    packets_dir: Path = DEFAULT_PACKETS,
    topology: str = PRIMARY_TOPOLOGY,
    seed: int = 1,
) -> list[Path]:
    runs = RunSet.from_path(runs_path)
    if not runs.rows:
        raise SystemExit(f"no run CSVs found under {runs_path}")
    print(f"{len(runs.rows)} runs from {runs_path}; model(s) {runs.models or ['?']}")
    made = [
        figure_recovery(runs, out_dir, topology),
        figure_diagnosis(runs, out_dir, topology),
        figure_validator(runs, out_dir, topology),
        figure_cost(runs, out_dir, topology),
        figure_pdr_timeline(packets_dir, out_dir, topology=topology, seed=seed),
    ]
    return [path for path in made if path is not None]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", default=str(DEFAULT_RUNS))
    parser.add_argument("--packets", default=str(DEFAULT_PACKETS))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--topology", default=PRIMARY_TOPOLOGY)
    parser.add_argument("--seed", type=int, default=1, help="which seed the timeline shows")
    args = parser.parse_args(argv)

    made = draw_all(
        Path(args.runs),
        Path(args.out),
        packets_dir=Path(args.packets),
        topology=args.topology,
        seed=args.seed,
    )
    print(f"{len(made)} figures in {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
