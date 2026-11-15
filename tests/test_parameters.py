"""Tests for the parameter registry and the environment record.

The important one is :func:`test_no_unregistered_numeric_constants`. It is a
*governance* test rather than a correctness test: it fails when somebody (me, next
week) adds a numeric constant to the simulator without putting it in the paper's
parameter table. A parameter that exists in the code but not in the table is a result
nobody can reproduce, and that failure mode is silent unless a test makes noise.
"""

from __future__ import annotations

from meshsim import parameters
from meshsim.network import DEFAULT_OGM_INTERVAL_S, DEFAULT_SPACING_M

from experiments.environment import environment_record, flat_record, git_state


# --- the registry ----------------------------------------------------------------


def test_no_unregistered_numeric_constants() -> None:
    """Every numeric constant in the simulator is in the table, or exempt with a reason."""
    missing = parameters.unregistered_constants()
    assert missing == [], (
        "these constants are not in the paper's parameter table: "
        f"{missing}. Add them to PARAMETERS, or to EXEMPT_CONSTANTS with a reason."
    )


def test_every_parameter_resolves_to_a_live_value() -> None:
    """A registry entry that names a missing attribute must fail loudly, not silently."""
    for parameter in parameters.PARAMETERS:
        assert parameter.value is not None, parameter.name
        assert parameter.formatted_value != ""


def test_the_registry_reads_the_code_and_does_not_copy_it() -> None:
    """The anti-drift property: the table's value *is* the code's value.

    Monkey-patching the module constant must change what the table reports. If this
    test ever fails, somebody has pasted a literal into the registry and the paper's
    table can now disagree with the simulator.
    """
    import meshsim.network as network

    entry = next(
        p for p in parameters.PARAMETERS if p.attribute == "DEFAULT_OGM_INTERVAL_S"
    )
    assert entry.value == DEFAULT_OGM_INTERVAL_S
    original = network.DEFAULT_OGM_INTERVAL_S
    try:
        network.DEFAULT_OGM_INTERVAL_S = 2.5
        assert entry.value == 2.5
    finally:
        network.DEFAULT_OGM_INTERVAL_S = original


def test_parameter_names_are_unique() -> None:
    names = [parameter.name for parameter in parameters.PARAMETERS]
    assert len(names) == len(set(names))


def test_tuning_seeds_are_disjoint_from_the_measured_seeds() -> None:
    """A baseline tuned on the seeds it is measured on would be a hindsight controller.

    This is a validity property, not a style choice: the rule thresholds and the
    best_static grid are fitted on TUNING_SEEDS, and every reported run uses the
    primary or secondary seeds. The sets must not overlap.
    """
    measured = set(parameters.PRIMARY_SEEDS) | set(parameters.SECONDARY_SEEDS)
    assert measured.isdisjoint(set(parameters.TUNING_SEEDS))
    assert len(parameters.PRIMARY_SEEDS) == 10  # preregistration §4
    assert len(parameters.TUNING_SEEDS) == 5


def test_the_overhead_budget_is_a_binding_constraint() -> None:
    """It must forbid *something* the action menu can ask for, or it is decoration.

    Halving the OGM interval on every node doubles the control rate (factor 2.0), so a
    budget of 1.5 rejects it while still allowing the same change on half the mesh.
    """
    assert 1.0 < parameters.OVERHEAD_BUDGET_FACTOR < 2.0


def test_the_table_renders_every_parameter() -> None:
    table = parameters.to_table()
    for parameter in parameters.PARAMETERS:
        assert parameter.name in table
    for group in parameters.groups():
        assert f"## {group}" in table


def test_csv_export_round_trips(tmp_path) -> None:
    import csv

    path = parameters.write_csv(tmp_path / "parameters.csv")
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(parameters.PARAMETERS)
    spacing = next(row for row in rows if row["name"] == "Node spacing")
    assert spacing["value"] == f"{DEFAULT_SPACING_M:g}"
    assert spacing["defined_in"] == "meshsim.network.DEFAULT_SPACING_M"


# --- the environment record ------------------------------------------------------


def test_environment_record_has_the_fields_the_plan_requires() -> None:
    """CPU, RAM, OS, Python and library versions, git commit, model id, date."""
    record = environment_record(now="2026-11-15T12:00:00+00:00")
    assert record["recorded_at_utc"] == "2026-11-15T12:00:00+00:00"
    assert record["machine"]["cpu_count_logical"] >= 1
    assert record["machine"]["os"]
    assert record["machine"]["python"]
    assert record["packages"]["networkx"] != "not installed"
    assert record["packages"]["simpy"] != "not installed"
    assert "llm_model" in record["llm"]


def test_the_git_commit_is_recorded_with_its_dirty_flag() -> None:
    """A result produced from uncommitted code is not reproducible; the record says so."""
    state = git_state()
    assert state["git_commit"] != "unknown", "tests run inside the repository"
    assert len(state["git_commit"]) == 40
    assert state["git_dirty"] in (True, False)


def test_the_record_never_contains_a_credential_or_a_personal_name() -> None:
    """These rows end up in a public repository, so the record is deliberately thin.

    The API key is never read, and the machine name and user name are not collected:
    none of the three is needed to reproduce a run.
    """
    import json

    serialised = json.dumps(environment_record()).lower()
    assert "llm_api_key" not in serialised or "llm_api_key_present" in serialised
    for forbidden in ("api_key", "secret", "token", "password"):
        assert f'"{forbidden}"' not in serialised
    import platform

    hostname = platform.node().lower()
    if hostname:
        assert hostname not in serialised


def test_flat_record_is_one_csv_row_with_prefixed_columns() -> None:
    flat = flat_record(now="2026-11-15T12:00:00+00:00")
    assert all(key.startswith("env_") for key in flat)
    assert flat["env_pkg_networkx"]
    assert flat["env_git_commit"]
    assert not any(isinstance(value, (dict, list)) for value in flat.values())
