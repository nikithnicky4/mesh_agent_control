"""Tests for the figure layer.

A test cannot tell whether a chart is *readable* -- that needs eyes, and the figures
were looked at. What a test can pin is the part that silently rots: that the palette
stays the validated one, that identity is never carried by colour alone, that a
missing cell skips a figure instead of raising, and that every figure the paper
cites is actually produced from the data it claims to use.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from experiments.figures import (
    SERIES,
    SURFACE,
    RunSet,
    _pdr_buckets,
    draw_all,
    figure_cost,
    figure_diagnosis,
    figure_pdr_timeline,
    figure_recovery,
    figure_validator,
)

#: The categorical hues that passed `validate_palette.js --mode light`
#: (lightness band, chroma floor, CVD separation, normal-vision floor). Changing a
#: hue here without re-running that script is exactly the regression this guards.
#:
#: `#9c27b0` was added on 2026-12-01 for amendment A11's `agents_local` arm and was
#: validated before use, not after. Measured against every existing hue, not only its
#: neighbours, because the arm it is compared with varies by figure:
#:
#:     vs #1baf7a (agents)      normal dE 38.2, deutan 22.5   <- the H5 comparison
#:     vs #eda100               normal dE 40.2, deutan 38.8
#:     vs #eb6834               normal dE 29.5, protan 28.5
#:     vs #e87ba4               normal dE 23.9, protan 22.9
#:     vs #2a78d6 (fixed)       normal dE 21.8, deutan  6.5   <- WARN, see below
#:
#: The one warning is deutan 6.5 against the blue baseline, which the validator puts in
#: the 6-8 floor band: legal ONLY with a secondary encoding. Every series here already
#: carries one -- its own line style, marker and hatch -- which
#: `test_every_series_has_a_non_colour_channel` enforces, so the condition is met by
#: construction rather than by promise.
#:
#: Known and pre-existing, recorded here so it is not rediscovered as if it were new:
#: under `--pairs all` the ORIGINAL five already fail on #e87ba4 (single_agent) against
#: #eb6834 (rules), normal dE 12.9, below the floor of 15. The project's standard is the
#: validator's default adjacent-pair check, which the full six-hue set passes. The two
#: arms in that pair are never the subject of the same comparison, but any figure drawing
#: both relies on their hatch and marker to separate them.
VALIDATED_HUES = {"#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#9c27b0"}


def row(controller: str, scenario: str, seed: int, **metrics: float) -> dict[str, str]:
    base = {
        "run_id": f"4x4_grid_{scenario}_{controller}_seed{seed:02d}",
        "controller": controller,
        "scenario": scenario,
        "topology": "4x4_grid",
        "seed": str(seed),
        "env_llm_model": "test-model",
    }
    base.update({key: str(value) for key, value in metrics.items()})
    return base


@pytest.fixture
def runs() -> RunSet:
    rows = []
    for scenario in ("S1", "S2", "S3", "S4", "S5", "S6"):
        for seed in range(1, 6):
            for controller, recovery, accuracy, unsafe, calls in (
                ("fixed", 120.0, 0.0, 0.0, 0.0),
                ("rules", 80.0, 0.4, 0.0, 0.0),
                ("best_static", 40.0, 0.0, 0.0, 0.0),
                ("agents", 30.0, 0.9, 0.0, 12.0),
                ("agents_no_validator", 35.0, 0.9, 2.0, 11.0),
                ("single_agent", 60.0, 0.5, 1.0, 5.0),
            ):
                rows.append(
                    row(
                        controller,
                        scenario,
                        seed,
                        recovery_time_s=recovery + seed,
                        recovery_censored=1.0 if recovery >= 120.0 else 0.0,
                        diagnosis_accuracy=accuracy,
                        false_accusations=1.0 if controller == "single_agent" else 0.0,
                        unsafe_changes_applied=unsafe,
                        plans_blocked=1.0,
                        pdr=0.9 - seed * 0.01,
                        llm_calls=calls,
                    )
                )
    return RunSet(tuple(rows))


# ------------------------------------------------------------------ the palette


def test_palette_is_the_validated_set() -> None:
    hues = {s.color for name, s in SERIES.items() if name != "best_static"}
    assert hues == VALIDATED_HUES


def test_best_static_is_neutral_not_a_hue() -> None:
    """The hindsight ceiling is a reference line, not a competitor, and must not
    take a categorical slot."""
    assert SERIES["best_static"].color not in VALIDATED_HUES


def test_every_series_has_a_non_colour_channel() -> None:
    """CVD separation on the worst adjacent pair is dE 5.8 under tritanopia, so the
    figures must never rely on hue alone -- and this is also what makes them
    survive a greyscale print."""
    for name, series in SERIES.items():
        assert series.linestyle, name
        assert series.marker or series.hatch, name


def test_series_identities_are_distinct() -> None:
    colors = [s.color for s in SERIES.values()]
    assert len(colors) == len(set(colors))


# ------------------------------------------------------------------- rendering


def test_every_figure_is_written(tmp_path: Path, runs: RunSet) -> None:
    for draw in (figure_recovery, figure_diagnosis, figure_validator, figure_cost):
        path = draw(runs, tmp_path)
        assert path is not None and path.exists(), draw.__name__
        assert path.stat().st_size > 5_000, f"{draw.__name__} produced a near-empty file"


def test_a_missing_arm_skips_its_figure_instead_of_raising(tmp_path: Path) -> None:
    rows = [row("fixed", "S1", seed, recovery_time_s=10.0) for seed in range(1, 6)]
    only_fixed = RunSet(tuple(rows))
    assert figure_diagnosis(only_fixed, tmp_path) is None
    assert figure_validator(only_fixed, tmp_path) is None
    assert figure_cost(only_fixed, tmp_path) is None


def test_timeline_skips_when_there_are_no_packet_csvs(tmp_path: Path) -> None:
    assert figure_pdr_timeline(tmp_path / "nothing-here", tmp_path) is None


def test_pdr_buckets_counts_sent_and_delivered_per_bucket(tmp_path: Path) -> None:
    path = tmp_path / "p.csv"
    path.write_text(
        "sent_at_s,delivered\n"
        "0.0,True\n"
        "1.0,False\n"
        "5.0,True\n"
        "6.0,True\n",
        encoding="utf-8",
    )
    times, values = _pdr_buckets(path, bucket_s=5.0)
    assert times == [0.0, 5.0]
    assert values == [0.5, 1.0]


def test_timeline_renders_from_packet_csvs(tmp_path: Path) -> None:
    packets = tmp_path / "packets"
    packets.mkdir()
    for controller in ("fixed", "agents"):
        rows = ["sent_at_s,delivered"]
        for step in range(0, 300, 2):
            delivered = "False" if controller == "fixed" and step > 100 else "True"
            rows.append(f"{float(step)},{delivered}")
        (packets / f"4x4_grid_S4_{controller}_seed01_packets.csv").write_text(
            "\n".join(rows) + "\n", encoding="utf-8"
        )
    path = figure_pdr_timeline(packets, tmp_path)
    assert path is not None and path.exists()


def test_draw_all_writes_into_the_requested_directory(tmp_path: Path, runs: RunSet) -> None:
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    columns = sorted({key for r in runs.rows for key in r})
    lines = [",".join(columns)]
    for r in runs.rows:
        lines.append(",".join(r.get(column, "") for column in columns))
    (runs_dir / "all_runs.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    out = tmp_path / "figures"
    made = draw_all(runs_dir, out, packets_dir=tmp_path / "absent")
    assert len(made) == 4  # the timeline needs per-packet CSVs and is skipped
    assert all(path.parent == out for path in made)


def test_draw_all_refuses_an_empty_run_directory(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        draw_all(tmp_path, tmp_path / "out")


def test_surface_is_the_colour_the_palette_was_validated_against() -> None:
    assert SURFACE == "#fcfcfb"


def test_a_zero_bar_is_drawn_and_labelled_so_it_cannot_read_as_missing_data() -> None:
    """The defect: a zero-height bar renders identically to no bar at all.

    In the first `fig_diagnosis` the `agents` arm had no visible bar for S1, S2, S3 or
    S5. Those were real zeros, but a reader would reasonably conclude the data was
    missing. "Scored zero" and "was not run" must not look the same.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from experiments.figures import SERIES, _bars

    figure, axes = plt.subplots()
    try:
        _bars(
            axes,
            [0.0, 1.0, 2.0],
            [0.0, 0.5, 0.0],
            style=SERIES["agents"],
            width=0.8,
            fmt="{:.2f}",
            axis_top=1.0,
        )
        heights = [patch.get_height() for patch in axes.patches]
        assert all(h > 0 for h in heights), heights
        assert heights[1] == 0.5, "a real value is never inflated by the stub"

        labels = [t.get_text() for t in axes.texts]
        assert labels == ["0.00", "0.50", "0.00"], labels
    finally:
        plt.close(figure)


def test_range_whiskers_are_drawn_only_where_there_is_spread() -> None:
    """A median with no range invites over-reading; a flat range draws no whisker."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from experiments.figures import SERIES, _bars

    figure, axes = plt.subplots()
    try:
        before = len(axes.collections)
        _bars(
            axes,
            [0.0, 1.0],
            [0.5, 0.5],
            style=SERIES["agents"],
            width=0.8,
            fmt="{:.2f}",
            spread=[(0.2, 0.9), (0.5, 0.5)],
            axis_top=1.0,
        )
        # one vlines + two hlines for the bar that has spread; nothing for the flat one
        assert len(axes.collections) - before == 3
    finally:
        plt.close(figure)
