"""Tests for the runner: the run matrix, resumability, and the combined table.

These protect the *protocol*, not the simulator. A runner that quietly re-runs a cell,
loses a row, or orders the matrix by controller would not fail any simulator test, and
would invalidate the comparison.
"""

from __future__ import annotations

import csv

from meshsim.parameters import PRIMARY_SEEDS, RUN_ORDER_SEED

from experiments.run import RunSpec, build_matrix, combine, execute, main, parse_seeds, write_row


def small_matrix(**overrides):
    defaults = dict(
        scenarios=("S4", "N0"), controllers=("fixed", "rules"), seeds=(1, 2)
    )
    defaults.update(overrides)
    return build_matrix(**defaults)


# --- the run matrix --------------------------------------------------------------


def test_the_matrix_is_the_full_cross_product() -> None:
    matrix = small_matrix()
    assert len(matrix) == 2 * 2 * 2
    assert len({run.run_id for run in matrix}) == len(matrix)


def test_the_order_is_randomised_but_reproducible() -> None:
    """Not all of one controller first (threat I6), and the same order every time."""
    first = [run.run_id for run in small_matrix(seeds=PRIMARY_SEEDS)]
    second = [run.run_id for run in small_matrix(seeds=PRIMARY_SEEDS)]
    assert first == second, f"order seed {RUN_ORDER_SEED} must fix the permutation"

    controllers = [run.controller for run in small_matrix(seeds=PRIMARY_SEEDS)]
    blocks = [controllers[0]]
    for name in controllers[1:]:
        if name != blocks[-1]:
            blocks.append(name)
    assert len(blocks) > 2, "the controllers are not interleaved at all"


def test_a_run_id_identifies_the_cell_completely() -> None:
    run = RunSpec("S4", "rules", 7)
    assert run.run_id == "4x4_grid_S4_rules_seed07"
    # The topology is part of the id by name, not by node count: the secondary runs
    # include a random layout that has no rows and no columns, and two topologies with
    # the same node count (16-node grid and 16-node random) must not collide.
    on_random = RunSpec("S4", "rules", 7, topology="16_random")
    assert on_random.run_id == "16_random_S4_rules_seed07"
    assert on_random.run_id != run.run_id


def test_seed_ranges_are_parsed_both_ways() -> None:
    assert parse_seeds("1-5") == (1, 2, 3, 4, 5)
    assert parse_seeds("1,3,5") == (1, 3, 5)
    assert parse_seeds("1-3,7") == (1, 2, 3, 7)
    assert parse_seeds("2,2,2") == (2,)  # de-duplicated


# --- executing one cell ----------------------------------------------------------


def test_a_row_describes_the_run_and_the_machine_that_produced_it(tmp_path) -> None:
    row = execute(
        RunSpec("S4", "rules", 1, duration_s=150.0), log_dir=tmp_path / "logs"
    )
    for column in (
        "run_id",
        "scenario",
        "controller",
        "seed",
        "pdr",
        "recovery_time_s",
        "diagnosis_accuracy",
        "time_to_isolate_s",
        "false_accusations",
        "unsafe_changes_applied",
        "probe_packets_sent",
        "llm_calls",
        "wall_clock_s",
        "env_git_commit",
        "env_pkg_networkx",
        "env_llm_model",
    ):
        assert column in row, column
    assert row["topology"] == "4x4_grid"
    assert (tmp_path / "logs" / f"{row['run_id']}.json").exists()


def test_the_decision_log_is_written_next_to_the_row(tmp_path) -> None:
    """Every applied and rejected plan is kept: the audit trail of the experiment."""
    import json

    row = execute(RunSpec("S2", "rules", 1, duration_s=150.0), log_dir=tmp_path)
    log = json.loads((tmp_path / f"{row['run_id']}.json").read_text(encoding="utf-8"))
    assert log["controller"] == "rules"
    assert log["decisions"], "a run with a fault must have produced decisions"
    first = log["decisions"][0]
    assert "decision" in first and "verdict" in first


# --- resumability and the combined table -----------------------------------------


def test_a_run_whose_file_exists_is_skipped(tmp_path, capsys) -> None:
    """Free LLM tiers have daily caps, so the matrix must survive being continued."""
    out = tmp_path / "runs"
    argv = [
        "--controllers", "fixed",
        "--scenarios", "S4",
        "--seeds", "1",
        "--duration", "120",
        "--out", str(out),
    ]
    assert main(argv) == 0
    produced = list(out.glob("*.csv"))
    assert len(produced) == 1
    stamp = produced[0].stat().st_mtime_ns

    assert main(argv) == 0
    assert produced[0].stat().st_mtime_ns == stamp, "the row was rewritten"
    assert "1 already present" in capsys.readouterr().out


def test_nothing_is_written_into_the_project_when_out_is_elsewhere(tmp_path) -> None:
    """A smoke test must not be able to pollute results/raw or logs/."""
    out = tmp_path / "runs"
    main(["--controllers", "fixed", "--scenarios", "N0", "--seeds", "1",
          "--duration", "120", "--out", str(out)])
    assert (tmp_path / "runs_all_runs.csv").exists()
    assert (tmp_path / "runs_manifest.jsonl").exists()
    assert (tmp_path / "logs" / "runs").is_dir()


def test_two_batches_under_one_parent_do_not_overwrite_each_other(tmp_path) -> None:
    """Raw data must survive a second batch without the operator remembering to care.

    The runner skips a run whose CSV already exists, so the per-run CSVs were always
    safe. The *logs* were not: both batches wrote into one ``logs/`` directory, and a
    run of the same name in a later batch silently replaced the earlier batch's
    decision trail -- the one artefact that records what the agents actually said.
    """
    args = ["--controllers", "fixed", "--scenarios", "N0", "--seeds", "1",
            "--duration", "120", "--out"]
    main(args + [str(tmp_path / "first")])
    main(args + [str(tmp_path / "second")])

    for batch in ("first", "second"):
        assert (tmp_path / f"{batch}_all_runs.csv").exists()
        assert (tmp_path / f"{batch}_manifest.jsonl").exists()
        logs = sorted((tmp_path / "logs" / batch).glob("*.json"))
        assert len(logs) == 1, batch


def test_a_batch_keeps_its_prompt_log_out_of_the_default_directory(tmp_path) -> None:
    """The prompt log is *appended* to and a run id repeats across batches.

    Without scoping, a real run writes its prompts into the same file a mock run of
    the same cell wrote on an earlier day, and `logs/llm/<run>.jsonl` stops being the
    record of one experiment. This is not hypothetical: it happened on 2026-11-21,
    when the first real-model run appended 19 rows to a file holding 64 mock rows.
    """
    main([
        "--controllers", "agents", "--scenarios", "S4", "--seeds", "1",
        "--duration", "120", "--out", str(tmp_path / "batch_one"),
    ])
    scoped = sorted((tmp_path / "logs" / "batch_one" / "llm").glob("*.jsonl"))
    assert len(scoped) == 1, "the batch's prompts belong to the batch"
    assert scoped[0].read_text(encoding="utf-8").strip(), "the log must not be empty"


def test_combine_unions_the_columns_of_every_row(tmp_path) -> None:
    """An older row may predate a column that was added later; nothing is dropped."""
    directory = tmp_path / "runs"
    write_row(directory / "a.csv", {"run_id": "a", "pdr": 0.9})
    write_row(directory / "b.csv", {"run_id": "b", "pdr": 0.8, "new_column": 1})
    destination = combine(directory, tmp_path / "all.csv")
    assert destination is not None
    with destination.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert {row["run_id"] for row in rows} == {"a", "b"}
    assert rows[0]["new_column"] == ""  # missing, not absent


def test_a_dry_run_changes_nothing(tmp_path) -> None:
    out = tmp_path / "runs"
    assert main(["--dry-run", "--controllers", "fixed", "--out", str(out)]) == 0
    assert not out.exists()


def test_run_counts_reports_runs_only_and_never_a_placeholder_arm() -> None:
    """The package's run table must not invent an arm, and must not count quarantined runs.

    Both failures were live in the submitted package. `results/raw/lora/training_loss.csv`
    is one row per logged optimiser step and carries neither `controller` nor
    `env_llm_model`, so its 120 rows were bucketed under a single `? @ ?` key and printed
    as if 120 runs existed. And `results/raw/quarantine/` was scanned like any other arm,
    which made `mesh-qwen05b-tuned:v1` read 19 runs when the arm has 15 -- the three
    quarantined runs cannot be tied to a commit hash, which is the whole reason they were
    set aside. `experiments.arms` already excludes both; this asserts the package agrees.
    """
    from experiments.final_package import run_counts

    counts = run_counts()
    assert counts, "no arms counted at all"
    assert "? @ ?" not in counts
    for key in counts:
        controller, _, model = key.partition(" @ ")
        assert controller and controller != "?", key
        assert model and model != "?", key
    assert counts.get("agents_local @ mesh-qwen05b-tuned:v1") == 15
