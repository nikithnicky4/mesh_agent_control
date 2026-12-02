"""The schema-valid answer rate of amendment A11.1, scored from the prompt logs.

    python -m experiments.schema_valid                       # score every agents_local run
    python -m experiments.schema_valid --out <path.csv>
    python -m experiments.schema_valid --logs <dir> --runs <glob>

**Why this is scored after the fact instead of inside the runner.** A11.1 defines the
schema-valid answer rate as a run-level measurement and H6a-H6c and H7a -- the headline
tests of two hypotheses -- are judged on it. It is **not** a column in the run CSVs: the
runner records ``malformed_answers``, which counts something narrower. Discovered
2026-12-01 with the H5 batch already running.

Adding the column to the runner was the wrong fix, for a reason that is worth writing down.
A11.3 states that H6's 3B arm is **read out of the H5 batch rather than re-run**. A column
added now would exist for the 0.5B and 1.5B arms and be missing for the 3B arm, so H6a and
H6b -- both of which need 3B values -- could not be computed at all without re-running 70
runs there was no time for.

The prompt logs already hold every answer verbatim, so the rate is recoverable exactly.
Scoring it here is also what A11.1's own parser requirement asks for: *every arm must
extract JSON with the same function*, and one scorer applied to every arm's logs after the
fact is the strongest possible form of that guarantee -- stronger than the same function
called from three code paths.

**Nothing here is a judgement call made after seeing data.** The legal sets below are read
out of the prompt the models were given (``src/agents/prompts/local_agent.v1.md``), not
chosen now, and the arithmetic is A11.1's four clauses.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
LOG_DIR = REPO / "logs" / "llm"

from experiments.arms import default_log_dirs  # noqa: E402
OUT_DEFAULT = REPO / "results" / "raw" / "schema_valid.csv"

#: The six causes offered by `local_agent.v1.md`, verbatim. Naming anything else is an
#: illegal cause under A11.1.
LEGAL_CAUSES: frozenset[str] = frozenset(
    {"blackhole", "grayhole", "interference", "failure", "mobility", "healthy"}
)

#: The action menu of `local_agent.v1.md`. The split matters: A11.3 counts "a self-only
#: action kind aimed at another node" as invalid, so the kind -> target pairing is part of
#: the schema check and not only of the validator's job.
NEIGHBOUR_KINDS: frozenset[str] = frozenset({"blacklist_neighbor"})
SELF_ONLY_KINDS: frozenset[str] = frozenset(
    {"set_ogm_interval", "set_tx_power", "set_channel"}
)
NO_TARGET_KINDS: frozenset[str] = frozenset({"no_action"})
LEGAL_KINDS: frozenset[str] = NEIGHBOUR_KINDS | SELF_ONLY_KINDS | NO_TARGET_KINDS

#: The 16 node ids of the confirmatory 4x4 grid, from `meshsim.scenarios.TOPOLOGIES`.
#:
#: This is the implementation of A11.1's "a currently-existing node id", and the choice is
#: stated rather than buried: validity is judged against the mesh's whole address space, not
#: against which nodes were alive at that instant. A node that has failed still *has* an id;
#: refusing to act on a dead node is the validator's job (and is counted in
#: `local_rejections`), not a question of whether the answer was well-formed. Scoring it the
#: other way would also make the schema-valid rate depend on the scenario, which would defeat
#: its purpose in H6, where the whole point is to compare models rather than scenarios.
GRID_4X4_NODES: frozenset[str] = frozenset(
    f"n{row}{col}" for row in range(4) for col in range(4)
)

_OBJECT = re.compile(r"\{.*\}", re.S)
_SINGLE_ID = re.compile(r"^n\d\d$")


@dataclass
class RunScore:
    """One run's schema-valid rate, with the breakdown that makes it auditable."""

    run_id: str
    model: str = ""
    answers: int = 0
    valid: int = 0
    reasons: Counter[str] = field(default_factory=Counter)
    #: Mock-backend answers skipped, reported so the exclusion is visible, not silent.
    skipped_mock: int = 0

    @property
    def rate(self) -> float:
        """Valid answers over answers *produced*, as A11.1 divides it."""
        return self.valid / self.answers if self.answers else 0.0

    def as_row(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "env_llm_model": self.model,
            "answers_produced": self.answers,
            "schema_valid_answers": self.valid,
            "schema_valid_rate": round(self.rate, 6) if self.answers else "",
            "invalid_by_reason": "|".join(
                f"{k}={v}" for k, v in sorted(self.reasons.items())
            ),
        }


def score_answer(response: str, *, nodes: frozenset[str] = GRID_4X4_NODES) -> str | None:
    """``None`` if the answer is schema-valid, else the reason it is not.

    A11.1's clauses, in its order: parses as JSON, names a legal cause, names a legal
    action kind, and names exactly one target that is an existing node id. The kind ->
    target pairing is checked too, per A11.3.
    """
    if not response or not response.strip():
        return "empty"

    match = _OBJECT.search(response)
    if match is None:
        return "unparseable"
    try:
        answer = json.loads(match.group(0))
    except (ValueError, TypeError):
        return "unparseable"
    if not isinstance(answer, dict):
        return "unparseable"

    if answer.get("cause") not in LEGAL_CAUSES:
        return "illegal_cause"

    action = answer.get("action")
    if not isinstance(action, dict):
        return "illegal_kind"
    kind = action.get("kind")
    if kind not in LEGAL_KINDS:
        return "illegal_kind"

    # `no_action` needs no target, and A11.1 asks for a target only where the menu has
    # one. A stray target beside `no_action` is not counted against the answer: the menu
    # prints "--" for it, so there is nothing for the model to get wrong.
    if kind in NO_TARGET_KINDS:
        return None

    target = action.get("target")
    if not isinstance(target, str) or not target.strip():
        return "missing_target"
    target = target.strip()
    if not _SINGLE_ID.match(target):
        # Catches "n10, n11", "all neighbours", "n10 (my next hop)" and bare prose.
        return "multi_or_malformed_target"
    if target not in nodes:
        return "nonexistent_target"
    return None


def score_log(
    path: Path,
    *,
    nodes: frozenset[str] = GRID_4X4_NODES,
    include_mock: bool = False,
) -> RunScore:
    """Score one run's prompt log. Only real-model local-agent calls are counted.

    **Mock answers are excluded, and that is not an optional nicety.** `logs/llm/` still
    holds the mock pilot's logs (`S4_agents_local.jsonl`, 660 answers, `backend="mock"`).
    The mock emits a canned well-formed answer, so letting those rows in put 1 032
    guaranteed-valid answers into the pool and inflated the rate towards 1.0 for free.
    Caught 2026-12-01 by noticing a `mock` row in the per-model breakdown -- which is why
    that breakdown is printed rather than only the pooled number.
    """
    score = RunScore(run_id=path.stem)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not str(record.get("agent", "")).startswith("local:"):
            continue
        if not include_mock and (
            record.get("backend") == "mock" or record.get("model") == "mock"
        ):
            score.skipped_mock += 1
            continue
        score.model = score.model or record.get("model", "")
        score.answers += 1
        reason = score_answer(record.get("response") or "", nodes=nodes)
        if reason is None:
            score.valid += 1
        else:
            score.reasons[reason] += 1
    return score


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    # Several directories, because each H6 arm wrote its prompt logs under its own
    # --out tree. One scorer over all of them is the point of A11.1: the same four
    # clauses applied to every arm, never a per-arm scorer that could drift.
    parser.add_argument(
        "--logs",
        nargs="+",
        # Every arm, not just the main one. final_package re-runs this with no
        # arguments, and on 2026-12-02 that replaced an all-arms 138-run rate file
        # with 45 rows of 3B -- which silently removed H6a-c and H7a from the
        # analysis, because their metric no longer existed. See experiments/arms.py.
        default=[str(p) for p in default_log_dirs()],
    )
    # Run-id shaped names only. The bare `S4_agents_local.jsonl` style belongs to the
    # mock pilot, which predates per-run logging and must not be scored (see score_log).
    parser.add_argument("--runs", default="4x4_grid_*_agents_local_seed*.jsonl")
    parser.add_argument(
        "--include-mock",
        action="store_true",
        help="score mock-backend answers too (never for a reported result)",
    )
    parser.add_argument("--out", default=str(OUT_DEFAULT))
    args = parser.parse_args(argv)

    paths = sorted(
        path for directory in args.logs for path in Path(directory).glob(args.runs)
    )
    if not paths:
        print(f"no logs matching {args.runs} in {', '.join(args.logs)}")
        return 1

    scores = [score_log(path, include_mock=args.include_mock) for path in paths]
    skipped = sum(s.skipped_mock for s in scores)
    scores = [s for s in scores if s.answers]
    if skipped:
        print(f"excluded {skipped} mock-backend answers (not real-model data)")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    columns = list(scores[0].as_row()) if scores else []
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for score in scores:
            writer.writerow(score.as_row())

    total_answers = sum(s.answers for s in scores)
    total_valid = sum(s.valid for s in scores)
    reasons: Counter[str] = Counter()
    for score in scores:
        reasons.update(score.reasons)

    print(f"{len(scores)} runs, {total_answers} answers produced")
    print(
        f"schema-valid: {total_valid}/{total_answers} "
        f"({total_valid / total_answers:.4f} pooled)" if total_answers else "no answers"
    )
    print(f"invalid by reason: {dict(reasons.most_common()) or 'none'}")
    by_model: dict[str, tuple[int, int]] = {}
    for score in scores:
        valid, answers = by_model.get(score.model, (0, 0))
        by_model[score.model] = (valid + score.valid, answers + score.answers)
    for model, (valid, answers) in sorted(by_model.items()):
        print(f"  {model}: {valid}/{answers} = {valid / answers:.4f}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
