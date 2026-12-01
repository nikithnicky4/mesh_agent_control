"""Amendment A11's H5, H6 and H7 verdict rules, and the guard against partial verdicts.

The guard gets the most tests, because it caught a real defect. A11 refutes H5b "if fewer
than 3 of the 5 comparisons have the median in the predicted direction", and that sentence
assumes five comparisons exist. Applied while the batch was still running -- one scenario
finished out of five -- the same arithmetic returned *refuted*, and the analysis printed a
refutation of a preregistered hypothesis from a single scenario's data. A number like that
escaping into a paper is the failure mode this whole module exists to prevent.
"""

from __future__ import annotations

import csv
from pathlib import Path

from experiments.analyze import (
    CONFIRMATORY_SCENARIOS,
    H5A_SCENARIOS,
    H5B_SCENARIOS,
    MODEL_05B,
    MODEL_15B,
    MODEL_3B,
    PRIMARY_TOPOLOGY,
    REDUCED_SCENARIOS,
    REDUCED_SEEDS,
    RunSet,
    hypothesis_h5,
    hypothesis_h6,
)

SEEDS = range(1, 11)


def row(
    controller: str,
    scenario: str,
    seed: int,
    *,
    model: str = MODEL_3B,
    **metrics: float | str,
) -> dict[str, str]:
    base = {
        "run_id": f"{PRIMARY_TOPOLOGY}_{scenario}_{controller}_seed{seed:02d}",
        "controller": controller,
        "scenario": scenario,
        "topology": PRIMARY_TOPOLOGY,
        "seed": str(seed),
        "env_llm_model": model,
        "duration_s": "300.0",
        "fault_time_s": "100.0",
    }
    base.update({k: str(v) for k, v in metrics.items()})
    return base


def h5_runset(
    *,
    local_isolate: float = 20.0,
    central_isolate: float = 200.0,
    local_recovery: float = 30.0,
    central_recovery: float = 60.0,
    local_false: float = 2.0,
    central_false: float = 9.0,
    local_calls: float = 90.0,
    central_calls: float = 30.0,
    scenarios=CONFIRMATORY_SCENARIOS,
) -> RunSet:
    """A complete H5 matrix where the local arm wins every preregistered comparison."""
    rows = []
    for scenario in scenarios:
        for seed in SEEDS:
            # a spread, so the Mann-Whitney U has something to work with
            jitter = (seed % 3) * 0.5
            rows.append(
                row(
                    "agents_local",
                    scenario,
                    seed,
                    time_to_isolate_local_s=local_isolate + jitter,
                    recovery_time_s=local_recovery + jitter,
                    false_accusations=local_false,
                    llm_calls=local_calls + seed,
                )
            )
            rows.append(
                row(
                    "agents",
                    scenario,
                    seed,
                    time_to_isolate_local_s=central_isolate + jitter,
                    recovery_time_s=central_recovery + jitter,
                    false_accusations=central_false,
                    llm_calls=central_calls + seed,
                )
            )
    return RunSet(tuple(rows))


def by_id(hypotheses) -> dict[str, object]:
    return {h.id: h for h in hypotheses}


# ------------------------------------------------- the guard against partial verdicts


def test_a_partial_h5b_family_is_not_evaluated_rather_than_refuted() -> None:
    """The defect this guard exists for: one scenario of five must not refute H5b."""
    runs = h5_runset(scenarios=("S2",))
    h = by_id(hypothesis_h5(runs))["H5b"]
    assert h.overall == "not evaluated"
    assert any("INCOMPLETE" in n for n in h.notes)
    assert any("1 of 5" in n for n in h.notes)


def test_a_partial_h5a_family_is_not_evaluated() -> None:
    """H5a needs both S4 and S5; one of them is not a verdict."""
    runs = h5_runset(scenarios=("S4",))
    h = by_id(hypothesis_h5(runs))["H5a"]
    assert h.overall == "not evaluated"
    assert any("INCOMPLETE" in n for n in h.notes)


def test_a_pooled_comparison_missing_a_scenario_is_not_evaluated() -> None:
    """A pooled median over the scenarios that finished first is a scheduling artefact."""
    runs = h5_runset(scenarios=("S1", "S2", "S3"))
    hs = by_id(hypothesis_h5(runs))
    for hid in ("H5c", "H5d"):
        assert hs[hid].overall == "not evaluated", hid
        assert any("INCOMPLETE" in n for n in hs[hid].notes), hid


def test_the_overall_h5_is_not_evaluated_while_its_inputs_are() -> None:
    runs = h5_runset(scenarios=("S2",))
    h = by_id(hypothesis_h5(runs))["H5"]
    assert h.overall == "not evaluated"


# -------------------------------------------------------------- the H5 verdict rules


def test_h5_is_supported_when_h5a_and_h5c_both_are() -> None:
    hs = by_id(hypothesis_h5(h5_runset()))
    assert hs["H5a"].overall == "supported", [c.line() for c in hs["H5a"].family]
    assert hs["H5c"].overall == "supported"
    assert hs["H5"].overall == "supported"


def test_h5_is_refuted_when_h5a_points_the_wrong_way() -> None:
    """A11: refuted if H5a's median is not lower in BOTH S4 and S5."""
    hs = by_id(hypothesis_h5(h5_runset(local_isolate=200.0, central_isolate=20.0)))
    assert hs["H5a"].overall == "refuted"
    assert hs["H5"].overall == "refuted"


def test_h5c_tolerates_equal_medians_because_a11_says_not_higher() -> None:
    """The one place the direction test is non-strict, and why."""
    hs = by_id(hypothesis_h5(h5_runset(local_false=4.0, central_false=4.0)))
    h5c = hs["H5c"]
    assert h5c.family[0].favours_prediction, "equal medians satisfy 'not higher'"
    assert h5c.overall != "refuted"


def test_h5c_is_refuted_when_the_local_arm_accuses_more() -> None:
    hs = by_id(hypothesis_h5(h5_runset(local_false=14.0, central_false=2.0)))
    assert hs["H5c"].overall == "refuted"
    assert hs["H5"].overall == "refuted" or hs["H5"].overall == "not supported"


def test_h5b_and_h5d_do_not_decide_the_overall_verdict() -> None:
    """A11 reports both individually and excludes both from the H5 verdict."""
    # local recovers SLOWER and makes FEWER calls: H5b refuted, H5d refuted...
    hs = by_id(
        hypothesis_h5(
            h5_runset(local_recovery=90.0, central_recovery=30.0, local_calls=10.0,
                      central_calls=90.0)
        )
    )
    assert hs["H5b"].overall == "refuted"
    assert hs["H5d"].overall == "refuted"
    # ...yet H5 still follows H5a and H5c alone
    assert hs["H5"].overall == "supported"


def test_h5a_is_scored_on_the_local_definition_for_both_arms() -> None:
    h5a = by_id(hypothesis_h5(h5_runset()))["H5a"]
    assert h5a.metric == "time_to_isolate_local_s"
    assert len(h5a.family) == len(H5A_SCENARIOS)


def test_h5a_censored_runs_are_substituted_not_dropped() -> None:
    """A censored run is the maximum value, not missing data (section 3)."""
    rows = []
    for scenario in H5A_SCENARIOS:
        for seed in SEEDS:
            rows.append(
                row("agents_local", scenario, seed, time_to_isolate_local_s=20.0 + seed * 0.1)
            )
            # the centralised arm never isolates: blank value plus the censoring flag
            rows.append(
                row(
                    "agents",
                    scenario,
                    seed,
                    time_to_isolate_local_s="",
                    isolate_local_censored=1,
                )
            )
    h5a = by_id(hypothesis_h5(RunSet(tuple(rows))))["H5a"]
    assert h5a.family, "censored rows must not vanish from the sample"
    assert h5a.family[0].b.median == 200.0, "substituted with run_end - fault_time"


def test_n0_is_not_pooled_into_h5c_or_h5d() -> None:
    """A11, following A10: N0 is a control run, not a scenario of the matrix."""
    runs = h5_runset(scenarios=tuple(CONFIRMATORY_SCENARIOS) + ("N0",))
    hs = by_id(hypothesis_h5(runs))
    expected = len(CONFIRMATORY_SCENARIOS) * len(SEEDS)
    assert hs["H5c"].family[0].a.n == expected
    assert hs["H5d"].family[0].a.n == expected


# ------------------------------------------------------------------------ H6


def h6_runset(accuracy: dict[str, float]) -> RunSet:
    rows = []
    for model, acc in accuracy.items():
        for scenario in REDUCED_SCENARIOS:
            for seed in REDUCED_SEEDS:
                rows.append(
                    row(
                        "agents_local",
                        scenario,
                        seed,
                        model=model,
                        local_diagnosis_accuracy=acc + (seed % 3) * 0.01,
                    )
                )
    return RunSet(tuple(rows))


def write_rates(path: Path, runs: RunSet, rates: dict[str, float]) -> Path:
    """The scorer's CSV, including `env_llm_model`.

    The model column is not optional. A run_id does not name the model, so the three
    size arms of one cell share one -- without the column, one arm's rate overwrites
    another's and H6a compares an arm with itself.
    """
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["run_id", "env_llm_model", "schema_valid_rate"]
        )
        writer.writeheader()
        for i, r in enumerate(runs.rows):
            model = r["env_llm_model"]
            writer.writerow(
                {
                    "run_id": r["run_id"],
                    "env_llm_model": model,
                    "schema_valid_rate": rates[model] + (i % 3) * 0.001,
                }
            )
    return path


def test_h6_without_schema_valid_rates_says_so_and_withholds_a_verdict() -> None:
    runs = h6_runset({MODEL_3B: 0.8, MODEL_15B: 0.5, MODEL_05B: 0.2})
    h = hypothesis_h6(runs, PRIMARY_TOPOLOGY, Path("does-not-exist.csv"))
    assert h.overall == "not evaluated"
    assert any("schema-valid rates unavailable" in n for n in h.notes)


def test_h6_is_supported_when_validity_falls_monotonically_with_size(tmp_path) -> None:
    runs = h6_runset({MODEL_3B: 0.8, MODEL_15B: 0.5, MODEL_05B: 0.2})
    rates = write_rates(
        tmp_path / "sv.csv", runs, {MODEL_3B: 0.99, MODEL_15B: 0.70, MODEL_05B: 0.30}
    )
    h = hypothesis_h6(runs, PRIMARY_TOPOLOGY, rates)
    assert len(h.family) == 6, [c.name for c in h.family]
    assert h.overall == "supported", [c.line() for c in h.family]


def test_h6_is_refuted_when_no_schema_valid_comparison_holds(tmp_path) -> None:
    """Size inverted: the smallest model emits the most legal answers."""
    runs = h6_runset({MODEL_3B: 0.2, MODEL_15B: 0.5, MODEL_05B: 0.8})
    rates = write_rates(
        tmp_path / "sv.csv", runs, {MODEL_3B: 0.30, MODEL_15B: 0.70, MODEL_05B: 0.99}
    )
    h = hypothesis_h6(runs, PRIMARY_TOPOLOGY, rates)
    assert h.overall == "refuted"


def test_h6_uses_only_the_reduced_matrix(tmp_path) -> None:
    """S2/S4/S6 x seeds 1-5 (A11.3), even when seeds 6-10 exist in the batch."""
    rows = []
    for model in (MODEL_3B, MODEL_05B):
        for scenario in ("S1", "S2", "S4", "S6"):
            for seed in range(1, 11):
                rows.append(
                    row("agents_local", scenario, seed, model=model,
                        local_diagnosis_accuracy=0.5)
                )
    runs = RunSet(tuple(rows))
    rates = write_rates(tmp_path / "sv.csv", runs, {MODEL_3B: 0.9, MODEL_05B: 0.3})
    h = hypothesis_h6(runs, PRIMARY_TOPOLOGY, rates)
    n = h.family[0].a.n
    assert n == len(REDUCED_SCENARIOS) * len(REDUCED_SEEDS) == 15, n


# --------------------------------- the run_id collision, which is easy to reintroduce


def test_loading_two_arms_keeps_both_despite_the_shared_run_id(tmp_path) -> None:
    """A run_id does not name the model, so H5's 3B and H6's 0.5B share filenames.

    Keyed on run_id alone, loading both directories discarded every 0.5B row as a
    duplicate and H6a compared the 3B arm against itself. This test is the tripwire.
    """
    from experiments.analyze import load_rows

    for model, name in ((MODEL_3B, "runs"), (MODEL_05B, "h6-05b")):
        d = tmp_path / name
        d.mkdir()
        r = row("agents_local", "S4", 1, model=model, local_diagnosis_accuracy=0.5)
        with (d / f"{r['run_id']}.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(r))
            w.writeheader()
            w.writerow(r)

    loaded = load_rows(tmp_path / "runs", tmp_path / "h6-05b")
    assert len(loaded) == 2, "both arms must survive the de-duplication"
    assert {r["env_llm_model"] for r in loaded} == {MODEL_3B, MODEL_05B}
    assert len({r["run_id"] for r in loaded}) == 1, "and they really do share a run_id"


def test_a_resumable_batch_still_dedups_the_combined_csv(tmp_path) -> None:
    """The behaviour the (run_id, model) key must not break: one arm, counted once."""
    from experiments.analyze import load_rows

    r = row("agents_local", "S4", 1, local_diagnosis_accuracy=0.5)
    for name in ("4x4_grid_S4_agents_local_seed01.csv", "all_runs.csv"):
        with (tmp_path / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(r))
            w.writeheader()
            w.writerow(r)
    assert len(load_rows(tmp_path)) == 1
