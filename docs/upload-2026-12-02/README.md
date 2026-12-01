# Upload for 02.12.2026 — implementation and preliminary results

Seminar paper *Control of mesh networks using agents* (5766S Masterseminar Security
Engineering, University of Passau). Nikith, 2026-12-01.

Facts only. Nothing in this folder interprets a result or argues a position.

## What this upload contains

| file | contents |
|---|---|
| [`raw_results_table.csv`](raw_results_table.csv) | **the raw results table.** One row per *attempted* run — 420 rows: 413 completed and 7 crashed. 39 columns. |
| [`raw_results_table.md`](raw_results_table.md) | the same 420 rows, narrower column set, readable in a browser |
| [`hypothesis_summary.csv`](hypothesis_summary.csv) | one row per preregistered comparison: medians, n, U, p, Holm-adjusted p, A12, verdict |
| [`hypothesis_summary.md`](hypothesis_summary.md) | the same, plus runs per cell, the Wilson 95 % intervals for S6 diagnosis accuracy, and the censoring counts |
| [`status-h5-h7.md`](status-h5-h7.md) | status of the decentralised experiment: A11 frozen, build order, dates, and what does not yet exist |

Regenerate all four tables from the committed raw data:

```bash
python -m experiments.upload_tables
```

## The implementation

Repository root: [`../../README.md`](../../README.md) — install, run one scenario,
reproduce every result, the frozen model, the seeds, and the Docker image.

Tagged commit for this upload: **`upload-2026-12-02`**.

| | |
|---|---|
| code commit that produced every result row | `ff6cb5e` |
| model, all LLM runs | `mesh-qwen3b:v1` (Qwen2.5-3B, Q4_K_M, `num_ctx` 8192, temperature 0, seed 42) |
| seeds | 1–10 primary (confirmatory), 1–5 secondary |
| topology | 16-node 4×4 grid, 300 s runs, fault at t = 100 s, warm-up 10 s |
| tests | 346, all passing, on a mock LLM backend |

## The four hypotheses and their verdicts

Fixed in [`../preregistration.md`](../preregistration.md) before any main run, with eleven
dated amendments. Verdicts as produced by `python -m experiments.analyze`:

| | verdict | comparisons meeting all three conditions |
|---|---|---|
| **H1** diagnosis of a compound cause (S6) | **supported** | 1 of 1 |
| **H2** recovery time vs `fixed` and `rules` | **refuted** | 1 of 10 |
| **H3** time to isolate the attacker | **refuted** | 0 of 2 |
| **H4** effect of removing the validator | **supported** | 2 of 2 |

A comparison counts as supported only if the median is in the predicted direction, the
Holm-adjusted p is below 0.05, **and** the A12 effect size is at least small. Per-comparison
numbers are in `hypothesis_summary.md`.

## Things a reader should know before reading the table

1. **The per-cell sample sizes are not 10 everywhere.** Seven of 420 attempted runs crashed
   and were reported rather than re-run: `agents` has S4 = 9 and S5 = 8,
   `agents_no_validator` has S4 = 7 and S6 = 9. The crashed runs appear in the raw table
   with `status = crashed`, empty metric cells, and the exception in the `error` column.
2. **Censored runs are stored with an empty metric cell.** A run that never reached its
   target is censored; preregistration §3 substitutes `run_end − fault_time` = 200 s where
   the value is read. 160 runs are censored on recovery time and 155 on time to isolate.
   The `recovery_time_s_used` and `time_to_isolate_s_used` columns carry the substituted
   value, so the table shows the numbers the tests actually saw.
3. **The validator runs in shadow mode for every controller** — it always evaluates and
   records a verdict, and blocks only when the controller is `agents`. Without that, H4
   could not be measured.
4. **Every row carries its own environment record**: OS, CPU, RAM, Python and library
   versions, git commit, model id and date. Those columns are in the CSV.
5. **No decentralised result exists yet.** See `status-h5-h7.md`.
