# Final upload — Control of mesh networks using LLM-based agents

Seminar paper, 5766S Masterseminar Security Engineering, University of Passau.

Facts only. Nothing in this folder interprets a result or argues a position; the
interpretation is in the paper.

**Everything here is regenerated from the committed raw data by one command:**

```bash
python -m experiments.final_package
```

## Runs behind these numbers

| arm | completed runs |
|---|---|
| `? @ ?` | 120 |
| `agents @ mesh-qwen3b:v1` | 67 |
| `agents_local @ mesh-qwen05b-1000:v1` | 15 |
| `agents_local @ mesh-qwen05b-200:v1` | 15 |
| `agents_local @ mesh-qwen05b-base:v1` | 15 |
| `agents_local @ mesh-qwen05b-tuned:v1` | 19 |
| `agents_local @ mesh-qwen05b:v1` | 15 |
| `agents_local @ mesh-qwen15b:v1` | 15 |
| `agents_local @ mesh-qwen3b:v1` | 70 |
| `agents_no_validator @ mesh-qwen3b:v1` | 66 |
| `best_static @ mesh-qwen3b:v1` | 70 |
| `fixed @ mesh-qwen3b:v1` | 70 |
| `rules @ mesh-qwen3b:v1` | 70 |
| `single_agent @ mesh-qwen3b:v1` | 70 |

## Contents

| file | contents |
|---|---|
| [`raw_results_table.csv`](raw_results_table.csv) | one row per attempted run, every arm, crashed and censored runs included |
| [`raw_results_table.md`](raw_results_table.md) | the same rows, narrower columns, readable in a browser |
| [`hypothesis_summary.csv`](hypothesis_summary.csv) | one row per preregistered comparison: medians, n, U, p, Holm p, A12, verdict |
| [`hypothesis_summary.md`](hypothesis_summary.md) | every hypothesis H1-H7 with its verdict rule, notes and runs per cell |
| [`analysis_results.md`](analysis_results.md) | the full analysis write-up, including censoring lines per metric |
| [`analysis_summary.json`](analysis_summary.json) | the machine-readable summary the tables are rendered from |
| [`offline_baseline.md`](offline_baseline.md) | every model on the frozen 300-row subset, with Wilson intervals (exploratory) |
| [`cause_labels.csv`](cause_labels.csv) | the cause each model actually emits, per model -- a constant-label model scores that label's base rate, so the accuracy columns cannot be read without this |
| [`training_loss.csv`](training_loss.csv) | the LoRA training loss, 120 logged points over the three adapters, extracted from the committed Kaggle notebook by experiments/lora_loss.py |
| [`offline_baseline.csv`](offline_baseline.csv) | the same, machine-readable |
| [`refusals_by_check.csv`](refusals_by_check.csv) | what each validator refused, by check, both architectures |
| [`partition_evidence.csv`](partition_evidence.csv) | mesh_partitioned per run, derived from packet logs (exploratory) |
| [`isolation_local.csv`](isolation_local.csv) | A11's local isolation definition for runs that predate it, from packet evidence |
| [`dataset_DATASHEET.md`](dataset_DATASHEET.md) | the fine-tuning dataset: fields, size, class balance, generation, shuffle rule |
| [`offline_subset_v1.json`](offline_subset_v1.json) | the frozen 300 rows every offline model is scored on, with their hash |
| [`preregistration.md`](preregistration.md) | the preregistration and all twelve amendments |
| [`threats-to-validity.md`](threats-to-validity.md) | every threat, its mitigation and its status |
| [`results-discussion-cheatsheet.md`](results-discussion-cheatsheet.md) | the one-page Results & Discussion sheet |
| [`figures/`](figures/) | every figure as **PDF and PNG** |

## How to read the numbers

- **Verdicts** use the three conditions of preregistration §2 together: median in
  the predicted direction, Holm-adjusted two-sided p < 0.05, and Vargha–Delaney
  A₁₂ at least small. Nothing is called *better* or *faster* without its test and
  effect size beside it, and there is no fourth, softer word.
- **Censored runs are not missing data.** A run that never reached its target is
  recorded with an empty cell and its `*_censored` flag set, and §3 substitutes
  `run_end − fault_time` = 200 s wherever the value is read. The `*_used` columns
  carry the number every test actually saw.
- **Crashed runs are reported, not re-run.** They are why some cells are n = 9 or
  n = 8 rather than 10.
- **Three columns are derived, not instrumented** — the local isolation definition,
  `mesh_partitioned`, and the schema-valid rate — because amendment A11 defined
  them after the centralised runs existed. Each was reconstructed from committed
  raw data, no run was repeated, and `threats-to-validity.md` K8–K11 say what that
  costs. Comparisons built on them are **exploratory**.
- **`mesh_partitioned` 0/57 vs 34/56 is exploratory**, not a preregistered test.

## Amendment A12, written and not exercised

A12 permits a second machine behind a verification gate. **The gate was never run,
because it was never needed:** every evaluation row in this package was produced on
one laptop, and `env_machine_label` reads `laptop` in every row. Kaggle was used
only to train the LoRA adapters, which are not evaluation rows.

