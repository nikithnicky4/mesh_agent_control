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
import json
from pathlib import Path

import pytest

from experiments.analyze import (
    CONFIRMATORY_SCENARIOS,
    incomplete_runs,
    load_manifest,
    manifest_path,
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


# --------------------------------------------------------------------------- A11.2 scope
#
# Both tests below pin defects that were live when the full matrix finished, and that
# only appeared once the H6 arm directories were loaded alongside the main one. Each
# would have put a wrong number in the paper, and neither raised anything.


def test_h5_ignores_rows_from_other_models_because_a11_2_fixes_the_model() -> None:
    """A11.2: "H5 runs on the identical frozen model, mesh-qwen3b:v1."

    The local arm's 0.5B and 1.5B rows live under their own ``--out`` directories, so
    analysing the whole matrix in one pass hands H5 three models' rows with the same
    controller. Before the fix, H5's selections carried no ``model=`` filter: the smaller
    arms' rows entered H5's own cells, and H5b flipped one comparison from "not
    supported" to "refuted". That is architecture being judged partly by model size,
    which is the exact confound A11.2 exists to rule out.

    The property is stronger than "the filter is present": H5's verdicts must be
    *identical* whether or not the other arms are loaded.
    """
    clean = h5_runset()
    expected = {h.id: h.overall for h in hypothesis_h5(clean)}

    # The same matrix, plus local rows from both smaller models, chosen to drag every
    # H5 metric the wrong way. If any of them is read, a verdict moves.
    noise = []
    for model in (MODEL_05B, MODEL_15B):
        for scenario in CONFIRMATORY_SCENARIOS:
            for seed in REDUCED_SEEDS:
                noise.append(
                    row(
                        "agents_local",
                        scenario,
                        seed,
                        model=model,
                        time_to_isolate_local_s=200.0,
                        recovery_time_s=200.0,
                        false_accusations=99.0,
                        llm_calls=0.0,
                    )
                )
    polluted = RunSet(clean.rows + tuple(noise))

    assert {h.id: h.overall for h in hypothesis_h5(polluted)} == expected

    # And the cells really are 3B-only, not merely unchanged by luck.
    for hypothesis in hypothesis_h5(polluted):
        for comparison in hypothesis.family:
            assert comparison.a.n <= len(SEEDS) * len(CONFIRMATORY_SCENARIOS)


def test_each_arm_resolves_its_own_manifest_instead_of_the_main_one(tmp_path) -> None:
    """One manifest per arm, and each file counted once.

    An ``--out`` arm directory has no manifest inside it; the runner writes
    ``<name>_manifest.jsonl`` beside it. Without that sibling rule every arm fell
    through to ``results/raw/manifest.jsonl``, so three run directories resolved to the
    *same* file and its 7 incomplete runs were reported as 21. De-duplicating on
    ``run_id`` cannot repair that: the manifest records no model, so one ``run_id``
    legitimately exists once per arm.
    """
    raw = tmp_path / "raw"
    (raw / "runs").mkdir(parents=True)
    (raw / "h6-05b").mkdir()

    failed = {
        "run_id": f"{PRIMARY_TOPOLOGY}_S4_agents_seed06",
        "status": "error",
        "error": "KeyError",
    }
    ok = {"run_id": f"{PRIMARY_TOPOLOGY}_S2_agents_local_seed01", "status": "ok"}
    lines = [json.dumps(failed), json.dumps(ok)]
    (raw / "manifest.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    # The arm's own manifest: same run_id as the main one's ok entry, no failures.
    (raw / "h6-05b_manifest.jsonl").write_text(json.dumps(ok) + "\n", encoding="utf-8")

    assert manifest_path(raw / "runs") == raw / "manifest.jsonl"
    assert manifest_path(raw / "h6-05b") == raw / "h6-05b_manifest.jsonl"

    # What analyze() does: resolve, de-duplicate by file, then load.
    sources = list(
        dict.fromkeys(
            source
            for source in (manifest_path(raw / name) for name in ("runs", "h6-05b"))
            if source is not None
        )
    )
    assert len(sources) == 2, "the two arms must not collapse onto one file"
    entries = [entry for source in sources for entry in load_manifest(source)]
    assert len(incomplete_runs(entries)) == 1, "the one failure, counted once"


def test_an_arm_with_no_manifest_of_its_own_still_finds_the_batch_manifest(
    tmp_path,
) -> None:
    """The historical layout keeps working: no sibling file, fall back to the parent."""
    raw = tmp_path / "raw"
    (raw / "runs").mkdir(parents=True)
    (raw / "manifest.jsonl").write_text("{}\n", encoding="utf-8")
    assert manifest_path(raw / "runs") == raw / "manifest.jsonl"
    assert manifest_path(raw / "nothing-here") == raw / "manifest.jsonl"

def test_descriptives_include_the_local_arm():
    """descriptives.csv described six of the seven arms; the local arm was missing."""
    from experiments.analyze import CONTROLLERS

    assert "agents_local" in CONTROLLERS
    # Last, so the centralised rows keep the order they have always had.
    assert CONTROLLERS[-1] == "agents_local"


def test_the_per_controller_tables_do_not_pool_models():
    """agents_local is shared by H6's and H7's arms, so a controller-only select pools
    seven models into one row -- the defect that moved an H5b verdict, reappearing in
    descriptives.csv the moment the H6/H7 directories are passed to --runs."""
    from experiments.analyze import MODEL_3B, RunSet, cost_rows, descriptive_rows

    rows = [
        {"controller": "agents_local", "scenario": "S2", "seed": "1", "topology": "4x4_grid",
         "env_llm_model": MODEL_3B, "pdr": "0.80", "run_id": "a"},
        {"controller": "agents_local", "scenario": "S2", "seed": "2", "topology": "4x4_grid",
         "env_llm_model": MODEL_3B, "pdr": "0.90", "run_id": "b"},
        # Another model, same controller and cell. It must not enter the row.
        {"controller": "agents_local", "scenario": "S2", "seed": "1", "topology": "4x4_grid",
         "env_llm_model": "mesh-qwen05b-tuned:v1", "pdr": "0.10", "run_id": "c"},
    ]
    runs = RunSet(tuple(rows))

    described = [
        r for r in descriptive_rows(runs, "pdr", "4x4_grid", ("S2",))
        if r["controller"] == "agents_local"
    ]
    assert len(described) == 1
    assert described[0]["n"] == 2, described[0]
    assert float(described[0]["median"]) == pytest.approx(0.85)

    costed = [r for r in cost_rows(runs, "4x4_grid") if r["controller"] == "agents_local"]
    assert costed and costed[0]["runs"] == 2

def test_the_default_run_dirs_cover_every_arm_and_exclude_quarantine():
    """A run filename does not name the model, so each arm has its own --out tree.

    An arm left off --runs is silently absent and all_hypotheses prints "not evaluated"
    instead of failing. final_package re-runs analyze and figures with NO arguments, so
    on 2026-12-02 it overwrote a correct summary.json with one that said H6 and H7 were
    not evaluated. The default has to carry the arms, not the command line.
    """
    from experiments.analyze import ARM_DIRS, ROOT, default_run_dirs

    names = {p.name for p in ARM_DIRS}
    assert names == {
        "runs", "h6-05b", "h6-15b",
        "h7-tuned-05b", "h7-base-05b", "h7-tuned-05b-1000", "h7-tuned-05b-200",
    }, names

    # Directories that hold agents_local runs but are deliberately NOT analysed. Listed
    # here so that excluding them is a decision on the record rather than an oversight:
    #   pilot-local -- the 3-run harness pilot, run before the frozen model and A12, and
    #                  never part of the matrix.
    not_analysed = {"pilot-local"}

    # Every other arm directory that exists on disk must be in the list, so a new arm
    # cannot be produced and then quietly left out of the analysis.
    raw = ROOT / "results" / "raw"
    if raw.is_dir():
        on_disk = {
            d.name for d in raw.iterdir()
            if d.is_dir() and any(d.glob("*agents_local*.csv"))
        } - not_analysed
        assert on_disk <= names, f"arm directories not in ARM_DIRS: {on_disk - names}"

    # Quarantined runs are set aside for bad provenance and must never be counted.
    assert not any("quarantine" in str(p) for p in ARM_DIRS)
    assert not any("quarantine" in str(p) for p in default_run_dirs())


def test_figures_shares_the_same_default_as_analyze():
    """Two defaults would drift, and the figures are what the paper prints."""
    from experiments.analyze import default_run_dirs
    from experiments import figures

    assert figures.default_run_dirs is default_run_dirs

