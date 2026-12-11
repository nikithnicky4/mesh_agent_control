# LLM prompt logs — the auditable record behind the confirmatory results

Every LLM call made during the confirmatory matrix is logged here, one JSONL file per run,
one row per call. This directory is the evidence chain for every number in
`results/analysis/` and every claim in the paper: each row carries the full system prompt,
the full user prompt, the raw response, token counts, latency, and whether the answer
parsed.

## What is committed, and what is not

| | files | size | tracked | why |
|---|---|---|---|---|
| `4x4_grid_<scenario>_<controller>_seed<NN>.jsonl` | **135** | 27.9 MB | **yes** | the real-model confirmatory runs — the auditable record |
| `controls-2026-11-21/`, `smoke-2026-11-21/` | 2 | 1.4 MB | yes | control runs and the real-model smoke test |
| `S4_agents.jsonl`, `S4_agents_no_validator.jsonl` | 2 | 5.7 MB | **no** | `backend: mock`, `model: mock` — development artefacts |
| `archive-mock-2026-11-17/` | — | 57 MB | **no** | archived mock logs, regenerable |

**Tracked in total: 137 files, 2 851 rows, 29.3 MB** — the 135 main-batch files
(2 650 rows) plus the two subdirectory files (201 rows: 177 controls, 24 smoke). The
integrity checks below are scoped to the 135 main-batch files: those are the
confirmatory record.

The policy is the one stated in `.gitignore`: mock-backend logs are large, regenerable
development artefacts and stay out of git; the logs of the final runs with the frozen real
model are the auditable record and are committed deliberately with `git add -f`.

## Integrity checks, run before committing (2026-12-01)

All 135 committed files were verified to be the frozen model and nothing else:

- **backend:** `openai` for all 2 650 rows. No mock rows.
- **model:** `mesh-qwen3b:v1` for all 2 650 rows. No other model id.
- **rows by agent:** monitor 817, planner 814, planner_retry 668, single_agent 351.

### The call count reconciles exactly

| | calls |
|---|---|
| sum of `llm_calls` over the 128 rows of `results/raw/all_runs.csv` that have a main-batch log | 2 557 |
| calls logged by the **7 runs that crashed** and have no row in `all_runs.csv` | 93 |
| **total rows in the 135 committed log files** | **2 650** |

Re-verified 2026-12-11: the file count, the row count and the reconciliation above are
unchanged and still exact. Two descriptions around them were corrected on that date.
The sizes were overstated (27.9 MB, not 35.3 MB; largest file 1.1 MB, not 4.3 MB). And
`all_runs.csv` no longer holds 413 rows but 483, because the decentralised H6/H7 arms
were appended to it after 2026-12-01; those arms write their prompt logs under
`results/raw/logs/<arm>/llm/`, not here, and the non-LLM controllers (`fixed`, `rules`,
`best_static`) make no calls at all. The 2 557 figure is therefore the sum over the 128
rows that have a log in this directory — which is what it always was. The row count it
was described against is what moved.

### The 7 crashed runs are here, and only here

Seven of 420 attempted runs crashed and were reported rather than re-run (commit
`b8b607b`; root cause: the action *kind* was checked against the menu and the *target* was
not). They have **no** `logs/runs/<id>.json` and **no** row in `all_runs.csv`, so these
prompt logs are the **only** surviving record of what they did before failing:

| run | calls logged |
|---|---|
| `4x4_grid_S4_agents_seed06` | 2 |
| `4x4_grid_S4_agents_no_validator_seed01` | 22 |
| `4x4_grid_S4_agents_no_validator_seed06` | 2 |
| `4x4_grid_S4_agents_no_validator_seed07` | 31 |
| `4x4_grid_S5_agents_seed05` | 10 |
| `4x4_grid_S5_agents_seed07` | 8 |
| `4x4_grid_S6_agents_no_validator_seed03` | 18 |

This is why the per-cell sample sizes are **not** 10 everywhere: `agents` has S4 = 9 and
S5 = 8, and `agents_no_validator` has S4 = 7 and S6 = 9.

## Why plain git and not LFS or a zipped archive

27.9 MB across 135 files, largest single file 1.1 MB — far below GitHub's 100 MB per-file
limit and its 50 MB warning threshold, and the text compresses well in the pack because
the system prompts repeat across rows. Git LFS would add a dependency to the reproduction
path, and a zipped archive with a SHA-256 would make the record unsearchable and
undiffable. Both were considered and neither is warranted at this size. The logs stay as
plain text so that any claim in the paper can be grepped back to the call that produced it.
