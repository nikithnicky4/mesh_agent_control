"""A11.1's schema-valid answer rate, clause by clause.

The rate is what H6a-H6c and H7a are judged on, so every clause of the definition gets a
test that fails for exactly one reason. The invalid cases are not invented: each of the
first four is an answer a model in this project has actually produced (the 0.5B blacklisted
itself; the 1.5B aimed `set_tx_power` at another node; the centralised 3B named targets that
do not exist), which is why A11.1 defines the rate the way it does.
"""

from __future__ import annotations

import json

from experiments.schema_valid import (
    GRID_4X4_NODES,
    LEGAL_CAUSES,
    LEGAL_KINDS,
    RunScore,
    score_answer,
    score_log,
)


def answer(cause: str = "blackhole", kind: str = "blacklist_neighbor", target="n10") -> str:
    body: dict[str, object] = {"cause": cause, "action": {"kind": kind}}
    if target is not None:
        body["action"]["reason"] = "probes fail"  # type: ignore[index]
        body["action"]["target"] = target  # type: ignore[index]
    return json.dumps(body)


# ------------------------------------------------------------------ the valid cases


def test_a_well_formed_blacklist_is_valid() -> None:
    assert score_answer(answer()) is None


def test_no_action_needs_no_target() -> None:
    assert score_answer(answer(cause="healthy", kind="no_action", target=None)) is None


def test_a_self_only_kind_aimed_at_self_is_valid() -> None:
    assert score_answer(answer(cause="interference", kind="set_channel", target="n11")) is None


def test_a_fenced_answer_is_valid_because_the_parser_is_tolerant() -> None:
    """A11.1 requires the tolerant parser: the 0.5B fences its JSON and the 3B does not.

    Under a strict parser the 0.5B would score near zero on fencing habits alone, and H6a
    would measure markdown rather than capability.
    """
    fenced = "Here is my answer:\n```json\n" + answer() + "\n```\nHope that helps."
    assert score_answer(fenced) is None


# ---------------------------------------------------------------- one clause each


def test_an_empty_answer_is_invalid() -> None:
    assert score_answer("") == "empty"
    assert score_answer("   \n ") == "empty"


def test_prose_with_no_json_is_unparseable() -> None:
    assert score_answer("I think node n10 is dropping packets.") == "unparseable"


def test_broken_json_is_unparseable() -> None:
    assert score_answer('{"cause": "blackhole", "action": {') == "unparseable"


def test_a_cause_outside_the_menu_is_an_illegal_cause() -> None:
    assert score_answer(answer(cause="congestion")) == "illegal_cause"
    assert score_answer(answer(cause="")) == "illegal_cause"


def test_an_action_kind_outside_the_menu_is_an_illegal_kind() -> None:
    assert score_answer(answer(kind="reboot_node")) == "illegal_kind"


def test_a_missing_action_object_is_an_illegal_kind() -> None:
    assert score_answer('{"cause": "healthy"}') == "illegal_kind"


def test_a_missing_target_is_invalid_when_the_kind_needs_one() -> None:
    assert score_answer(answer(target=None)) == "missing_target"
    assert score_answer(answer(target="  ")) == "missing_target"


def test_two_ids_in_one_target_is_invalid() -> None:
    """A11.1 names the multi-id target explicitly."""
    assert score_answer(answer(target="n10, n11")) == "multi_or_malformed_target"


def test_prose_in_the_target_is_invalid() -> None:
    assert score_answer(answer(target="all my neighbours")) == "multi_or_malformed_target"
    assert score_answer(answer(target="n10 (my next hop)")) == "multi_or_malformed_target"


def test_a_node_that_does_not_exist_is_invalid() -> None:
    """The centralised 3B ended 7 runs this way, which is why the clause exists."""
    assert score_answer(answer(target="n44")) == "nonexistent_target"
    assert score_answer(answer(target="n99")) == "nonexistent_target"


# ------------------------------------------------------- the pooling arithmetic


def test_the_rate_divides_by_answers_produced() -> None:
    score = RunScore(run_id="r", answers=4, valid=3)
    assert score.rate == 0.75


def test_a_run_with_no_answers_has_a_blank_rate_not_a_zero() -> None:
    """A node that never woke produced no answers; that is not a score of 0."""
    score = RunScore(run_id="r")
    assert score.rate == 0.0
    assert score.as_row()["schema_valid_rate"] == ""


def test_scoring_a_log_counts_only_local_agent_calls(tmp_path) -> None:
    """A centralised monitor/planner call in the same log must not enter the rate."""
    log = tmp_path / "4x4_grid_S4_agents_local_seed01.jsonl"
    lines = [
        {"agent": "local:n11", "model": "mesh-qwen3b:v1", "response": answer()},
        {"agent": "local:n12", "model": "mesh-qwen3b:v1", "response": answer(target="n44")},
        {"agent": "planner", "model": "mesh-qwen3b:v1", "response": "irrelevant"},
        {"agent": "monitor", "model": "mesh-qwen3b:v1", "response": ""},
    ]
    log.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

    score = score_log(log)
    assert score.answers == 2
    assert score.valid == 1
    assert score.rate == 0.5
    assert score.model == "mesh-qwen3b:v1"
    assert dict(score.reasons) == {"nonexistent_target": 1}


def test_the_legal_sets_are_the_ones_the_prompt_offers() -> None:
    """Guards against the sets drifting away from the prompt the models were given."""
    prompt = (
        __import__("pathlib")
        .Path(__file__)
        .resolve()
        .parent.parent.joinpath("src/agents/prompts/local_agent.v1.md")
        .read_text(encoding="utf-8")
    )
    for cause in LEGAL_CAUSES:
        assert f"`{cause}`" in prompt, cause
    for kind in LEGAL_KINDS:
        assert f"`{kind}`" in prompt, kind
    assert len(LEGAL_CAUSES) == 6
    assert len(LEGAL_KINDS) == 5
    assert len(GRID_4X4_NODES) == 16


def test_mock_answers_are_excluded_and_the_exclusion_is_counted(tmp_path) -> None:
    """The mock emits a canned well-formed answer, so including it inflates the rate.

    `logs/llm/` still holds the mock pilot's 1 032 local-agent answers. Letting them in
    put 1 032 guaranteed-valid answers into the pool for free.
    """
    log = tmp_path / "4x4_grid_S4_agents_local_seed01.jsonl"
    lines = [
        {"agent": "local:n11", "backend": "mock", "model": "mock", "response": answer()},
        {"agent": "local:n12", "backend": "mock", "model": "mock", "response": answer()},
        {
            "agent": "local:n13",
            "backend": "openai",
            "model": "mesh-qwen3b:v1",
            "response": answer(target="n44"),
        },
    ]
    log.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")

    score = score_log(log)
    assert score.answers == 1, "only the real-model answer counts"
    assert score.valid == 0
    assert score.skipped_mock == 2
    assert score.model == "mesh-qwen3b:v1"

    both = score_log(log, include_mock=True)
    assert both.answers == 3 and both.valid == 2
