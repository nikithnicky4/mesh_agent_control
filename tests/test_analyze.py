"""Tests for the analysis layer.

The point of these tests is not that the arithmetic is right -- ``test_stats.py``
pins that -- but that the *decision rules* of the preregistration are the ones the
code applies: A9's 6-of-10 aggregation for H2, H3's categorical false-accusation
condition, H4's both-must-hold reading, and the refusal to evaluate a cell that has
not been run. Those are the rules a reader of the paper is entitled to check.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from experiments.analyze import (
    CONFIRMATORY_SCENARIOS,
    H2_SCENARIOS,
    NEGATIVE_CONTROL,
    PRIMARY_TOPOLOGY,
    RunSet,
    analyze,
    hypothesis_h1,
    hypothesis_h2,
    hypothesis_h3,
    hypothesis_h4,
    load_rows,
    numbers,
)


def row(
    controller: str,
    scenario: str,
    seed: int,
    *,
    topology: str = PRIMARY_TOPOLOGY,
    **metrics: float,
) -> dict[str, str]:
    """One run row, as the runner writes it: every value a string, as CSV gives them."""
    base = {
        "run_id": f"{topology}_{scenario}_{controller}_seed{seed:02d}",
        "controller": controller,
        "scenario": scenario,
        "topology": topology,
        "seed": str(seed),
        "env_llm_model": "test-model",
        "env_git_commit_short": "abc1234",
    }
    base.update({key: str(value) for key, value in metrics.items()})
    return base


def runset(*rows: dict[str, str]) -> RunSet:
    return RunSet(tuple(rows))


def separated(
    controller_a: str,
    controller_b: str,
    scenario: str,
    metric: str,
    *,
    low: float = 10.0,
    high: float = 100.0,
    n: int = 10,
) -> list[dict[str, str]]:
    """``n`` vs ``n`` runs, perfectly separated: A12 = 1 and p reaches its floor.

    At n = 10 the smallest attainable two-sided p is about 1.1e-5, so a perfectly
    separated pair is the only way to make a *supported* verdict in a test without
    hand-writing p-values.
    """
    out = []
    for seed in range(1, n + 1):
        out.append(row(controller_a, scenario, seed, **{metric: low + seed * 0.01}))
        out.append(row(controller_b, scenario, seed, **{metric: high + seed * 0.01}))
    return out


# ------------------------------------------------------------------- loading


def test_numbers_skips_blanks_and_non_numbers() -> None:
    rows = [{"pdr": "0.9"}, {"pdr": ""}, {"pdr": "n/a"}, {}]
    assert numbers(rows, "pdr") == [0.9]


def test_load_rows_deduplicates_on_run_id(tmp_path: Path) -> None:
    """A resumable batch writes per-run CSVs *and* a combined one; loading a directory
    must not count those runs twice."""
    header = "run_id,controller,scenario,topology,seed,pdr\n"
    body = "r1,fixed,S1,4x4_grid,1,0.9\n"
    (tmp_path / "per_run.csv").write_text(header + body, encoding="utf-8")
    (tmp_path / "all_runs.csv").write_text(header + body, encoding="utf-8")
    assert len(load_rows(tmp_path)) == 1


def test_load_rows_ignores_rows_without_a_run_id(tmp_path: Path) -> None:
    (tmp_path / "x.csv").write_text("run_id,pdr\n,0.5\nr1,0.9\n", encoding="utf-8")
    assert [r["run_id"] for r in load_rows(tmp_path)] == ["r1"]


def test_runset_filters_by_scenario_list_and_topology() -> None:
    runs = runset(
        row("agents", "S1", 1, pdr=0.9),
        row("agents", "S6", 1, pdr=0.5),
        row("agents", "S1", 1, topology="5x5_grid", pdr=0.1),
    )
    # Without a topology filter the scenario filter spans topologies, which is why
    # every confirmatory table passes PRIMARY_TOPOLOGY explicitly.
    assert runs.values("pdr", controller="agents", scenarios=("S1", "S6")) == [0.9, 0.5, 0.1]
    assert runs.values(
        "pdr", controller="agents", scenarios=("S1", "S6"), topology=PRIMARY_TOPOLOGY
    ) == [0.9, 0.5]
    assert runs.values("pdr", controller="agents", topology="5x5_grid") == [0.1]
    assert runs.topologies == ["4x4_grid", "5x5_grid"]


# ------------------------------------------------------------------------ H1


def test_h1_not_evaluated_when_a_cell_is_missing() -> None:
    runs = runset(*[row("agents", "S6", s, diagnosis_accuracy=1.0) for s in range(1, 11)])
    hypothesis = hypothesis_h1(runs)
    assert hypothesis.overall == "not evaluated"
    assert hypothesis.family == []
    assert any("not evaluated" in note for note in hypothesis.notes)


def test_h1_supported_needs_direction_test_and_effect() -> None:
    runs = runset(*separated("agents", "rules", "S6", "diagnosis_accuracy", low=1.0, high=0.0))
    hypothesis = hypothesis_h1(runs)
    assert hypothesis.overall == "supported"
    assert hypothesis.family[0].a12 == pytest.approx(1.0)


def test_h1_reports_false_accusations_beside_accuracy() -> None:
    """The claim is 'more often *at the same false-accusation rate*', so the rate has
    to appear in the output whatever the verdict is."""
    rows = separated("agents", "rules", "S6", "diagnosis_accuracy", low=1.0, high=0.0)
    for r in rows:
        r["false_accusations"] = "2" if r["controller"] == "agents" else "0"
    hypothesis = hypothesis_h1(runset(*rows))
    assert any("false accusations on S6, agents: total 20" in n for n in hypothesis.notes)
    assert any("false accusations on S6, rules: total 0" in n for n in hypothesis.notes)


# ------------------------------------------------------------------------ H2


def _h2_rows(supported_scenarios: tuple[str, ...]) -> list[dict[str, str]]:
    """Recovery-time rows where exactly the named scenarios favour ``agents``."""
    rows: list[dict[str, str]] = []
    for scenario in H2_SCENARIOS:
        agents_low = scenario in supported_scenarios
        for baseline in ("fixed", "rules"):
            for seed in range(1, 11):
                rows.append(
                    row(
                        "agents",
                        scenario,
                        seed,
                        recovery_time_s=10.0 + seed * 0.01 if agents_low else 100.0 + seed * 0.01,
                    )
                )
                rows.append(
                    row(
                        baseline,
                        scenario,
                        seed,
                        recovery_time_s=100.0 + seed * 0.01 if agents_low else 10.0 + seed * 0.01,
                    )
                )
    return rows


def test_h2_supported_at_six_of_ten_per_a9() -> None:
    """Three scenarios x two baselines = 6 supported comparisons: exactly A9's threshold."""
    hypothesis = hypothesis_h2(runset(*_h2_rows(("S1", "S2", "S3"))))
    assert len(hypothesis.family) == 10
    assert hypothesis.counts["supported"] == 6
    assert hypothesis.overall == "supported"


def test_h2_not_supported_at_four_of_ten() -> None:
    hypothesis = hypothesis_h2(runset(*_h2_rows(("S1", "S2"))))
    assert hypothesis.counts["supported"] == 4
    assert hypothesis.counts["refuted"] == 6
    # 6 refuted also meets A9's refutation threshold, and refutation is the stronger
    # reading of the same family -- but 4 supported must never read as supported.
    assert hypothesis.overall != "supported"


def test_h2_refuted_when_every_median_points_the_other_way() -> None:
    hypothesis = hypothesis_h2(runset(*_h2_rows(())))
    assert hypothesis.counts["refuted"] == 10
    assert hypothesis.overall == "refuted"


def test_h2_holm_is_applied_within_the_family_of_ten() -> None:
    hypothesis = hypothesis_h2(runset(*_h2_rows(("S1", "S2", "S3"))))
    assert all(c.p_adjusted is not None for c in hypothesis.family)
    assert all(c.p_adjusted >= c.p for c in hypothesis.family)  # type: ignore[operator]


def test_h2_flags_an_incomplete_family() -> None:
    rows = [r for r in _h2_rows(("S1",)) if r["scenario"] in ("S1", "S2")]
    hypothesis = hypothesis_h2(runset(*rows))
    assert len(hypothesis.family) == 4
    assert any("A9 assumes 10 comparisons" in note for note in hypothesis.notes)


def test_h2_notes_the_weak_scenarios_of_amendment_a8() -> None:
    hypothesis = hypothesis_h2(runset(*_h2_rows(("S1",))))
    assert any("amendment A8" in note for note in hypothesis.notes)


# ------------------------------------------------------------------------ H3


def _h3_rows(*, accusations: int) -> list[dict[str, str]]:
    rows = separated("agents", "rules", "S4", "time_to_isolate_s", low=10.0, high=100.0)
    rows += separated("agents", "rules", "S5", "time_to_isolate_s", low=10.0, high=100.0)
    for seed in range(1, 11):
        rows.append(
            row("agents", NEGATIVE_CONTROL, seed, false_accusations=float(accusations))
        )
    return rows


def test_h3_supported_when_faster_and_clean() -> None:
    hypothesis = hypothesis_h3(runset(*_h3_rows(accusations=0)))
    assert hypothesis.overall == "supported"
    assert any("condition met" in note for note in hypothesis.notes)


def test_h3_refuted_by_a_single_false_accusation_however_fast() -> None:
    """The timing comparisons are perfectly separated here; one accusation still
    refutes H3, because section 2 joins the two conditions with *and*."""
    hypothesis = hypothesis_h3(runset(*_h3_rows(accusations=1)))
    assert hypothesis.counts["supported"] == 2
    assert hypothesis.overall == "refuted"
    assert any("VIOLATED" in note for note in hypothesis.notes)


def test_h3_says_so_when_the_negative_control_is_absent() -> None:
    rows = separated("agents", "rules", "S4", "time_to_isolate_s")
    rows += separated("agents", "rules", "S5", "time_to_isolate_s")
    hypothesis = hypothesis_h3(runset(*rows))
    assert hypothesis.overall == "not supported"
    assert any("could not be checked" in note for note in hypothesis.notes)


# ------------------------------------------------------------------------ H4


def _h4_rows(*, unsafe_differs: bool, pdr_differs: bool) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for scenario in CONFIRMATORY_SCENARIOS:
        for seed in range(1, 11):
            offset = seed * 0.001
            rows.append(
                row(
                    "agents",
                    scenario,
                    seed,
                    unsafe_changes_applied=0.0 + offset,
                    pdr=0.9 + offset,
                    plans_blocked=1.0,
                )
            )
            rows.append(
                row(
                    "agents_no_validator",
                    scenario,
                    seed,
                    unsafe_changes_applied=(5.0 if unsafe_differs else 0.0) + offset,
                    pdr=(0.3 if pdr_differs else 0.9) + offset,
                )
            )
    return rows


def test_h4_supported_only_when_both_metrics_hold() -> None:
    hypothesis = hypothesis_h4(runset(*_h4_rows(unsafe_differs=True, pdr_differs=True)))
    assert hypothesis.counts["supported"] == 2
    assert hypothesis.overall == "supported"
    assert any("plans blocked" in note for note in hypothesis.notes)


def test_h4_one_of_two_reads_as_not_supported() -> None:
    """Section 2 leaves this case unnamed; the conservative reading is the one taken."""
    hypothesis = hypothesis_h4(runset(*_h4_rows(unsafe_differs=True, pdr_differs=False)))
    assert hypothesis.counts["supported"] == 1
    assert hypothesis.overall == "not supported"


def test_h4_refuted_when_neither_metric_differs() -> None:
    hypothesis = hypothesis_h4(runset(*_h4_rows(unsafe_differs=False, pdr_differs=False)))
    assert hypothesis.counts["supported"] == 0
    assert hypothesis.overall == "refuted"


# ------------------------------------------------------------------- artefacts


def test_analyze_writes_every_artefact_and_a_machine_readable_summary(tmp_path: Path) -> None:
    rows = _h2_rows(("S1", "S2", "S3")) + _h4_rows(unsafe_differs=True, pdr_differs=True)
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    columns = sorted({key for r in rows for key in r})
    lines = [",".join(columns)]
    for r in rows:
        lines.append(",".join(r.get(column, "") for column in columns))
    (runs_dir / "all_runs.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")

    out = tmp_path / "analysis"
    summary = analyze(runs_dir, out)

    for name in ("results.md", "summary.json", "descriptives.csv", "cost.csv", "comparisons.csv"):
        assert (out / name).exists(), name
    assert summary["models"] == ["test-model"]
    reloaded = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert [h["id"] for h in reloaded["hypotheses"]] == ["H1", "H2", "H3", "H4"]
    assert reloaded["hypotheses"][1]["verdict"] == "supported"
    report = (out / "results.md").read_text(encoding="utf-8")
    assert "A12" in report and "Holm" in report


def test_analyze_refuses_an_empty_directory(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        analyze(tmp_path, tmp_path / "out")
