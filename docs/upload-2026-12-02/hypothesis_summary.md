# Preliminary results — the four preregistered hypotheses

Model `mesh-qwen3b:v1`, topology `4x4_grid`, seeds 1–10. Code commit `5c9885e, ff6cb5e`. Analysis generated 2026-12-01T12:07:40+00:00.

Statistics as preregistered in §5: two-sided Mann–Whitney U, Vargha–Delaney A12, alpha = 0.05, Holm correction within each hypothesis family. A comparison counts as **supported** only if the median is in the predicted direction, the Holm-adjusted p < 0.05, and |A12| is at least small (≥ 0.56 or ≤ 0.44).

## Runs per cell

The 7 crashed runs fall in four cells. Every test below uses the sample sizes shown here, not 10 per cell.

| controller | S1 | S2 | S3 | S4 | S5 | S6 | N0 |
|---|---|---|---|---|---|---|---|
| fixed | 10 | 10 | 10 | 10 | 10 | 10 | 10 |
| rules | 10 | 10 | 10 | 10 | 10 | 10 | 10 |
| best_static | 10 | 10 | 10 | 10 | 10 | 10 | 10 |
| agents | 10 | 10 | 10 | **9** | **8** | 10 | 10 |
| agents_no_validator | 10 | 10 | 10 | **7** | 10 | **9** | 10 |
| single_agent | 10 | 10 | 10 | 10 | 10 | 10 | 10 |

Bold marks a cell below 10: `agents` S4 = 9 and S5 = 8; `agents_no_validator` S4 = 7 and S6 = 9.

## Comparisons, per hypothesis

### H1 — overall verdict: **supported**

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| S6 agents vs rules | 0.8333 | 0 | 10 | 10 | 100 | 8.512e-05 | 8.512e-05 | 1 | large | supported |

### H2 — overall verdict: **refuted**

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| S1 agents vs fixed | 5 | 5 | 10 | 10 | 50 | 1 | 1 | 0.5 | negligible | refuted |
| S2 agents vs fixed | 32.5 | 200 | 10 | 10 | 10 | 0.0007468 | 0.007468 | 0.1 | large | supported |
| S3 agents vs fixed | 7.5 | 7.5 | 10 | 10 | 50 | 1 | 1 | 0.5 | negligible | refuted |
| S4 agents vs fixed | 180 | 200 | 9 | 10 | 36 | 0.4393 | 1 | 0.4 | small | not supported |
| S5 agents vs fixed | 47.5 | 47.5 | 8 | 10 | 39.5 | 1 | 1 | 0.4938 | negligible | refuted |
| S1 agents vs rules | 5 | 5 | 10 | 10 | 50 | 1 | 1 | 0.5 | negligible | refuted |
| S2 agents vs rules | 32.5 | 12.5 | 10 | 10 | 81 | 0.01984 | 0.1587 | 0.81 | large | refuted |
| S3 agents vs rules | 7.5 | 7.5 | 10 | 10 | 50 | 1 | 1 | 0.5 | negligible | refuted |
| S4 agents vs rules | 180 | 10 | 9 | 10 | 84.5 | 0.001283 | 0.01154 | 0.9389 | large | refuted |
| S5 agents vs rules | 47.5 | 47.5 | 8 | 10 | 41.5 | 0.9289 | 1 | 0.5188 | negligible | refuted |

### H3 — overall verdict: **refuted**

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| S4 agents vs rules | 200 | 10 | 9 | 10 | 90 | 0.0001098 | 0.0002196 | 1 | large | refuted |
| S5 agents vs rules | 200 | 185 | 8 | 10 | 60 | 0.02833 | 0.02833 | 0.75 | large | refuted |

### H4 — overall verdict: **supported**

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| unsafe changes applied, S1-S6 pooled | 0 | 32 | 57 | 56 | 456 | 1.91e-14 | 3.819e-14 | 0.1429 | large | supported |
| PDR, S1-S6 pooled | 0.8832 | 0.8131 | 57 | 56 | 2158 | 0.001249 | 0.001249 | 0.6762 | medium | supported |

## S6 diagnosis accuracy — the two different numbers, each labelled

S6 diagnosis accuracy is reported two ways. They are different quantities and neither replaces the other, so every S6 number below says which it is.

| | quantity | agents | rules |
|---|---|---|---|
| **per-run median** (the preregistered test statistic for H1) | median over runs of each run's own accuracy | **0.8333** | **0.0** |
| **pooled proportion** (descriptive, with the Wilson interval) | all correct diagnoses / all diagnoses made, over the S6 runs | **0.8224** | **0.0238** |

The two disagree for `rules` and the difference is worth stating out loud: **the per-run median is 0.0, while the pooled proportion is 0.0238** — `rules` named the compound cause correctly in exactly **1 of 42** diagnoses, not in none of them. H1's verdict rests on the per-run median, which is the preregistered statistic.

### Wilson 95 % intervals on the **pooled proportion**

A Wilson interval is defined for a proportion, so it is computed on the pooled per-diagnosis counts, never on the per-run medians.

| arm | runs | diagnoses made | correct | **pooled proportion** | Wilson 95 % CI |
|---|---|---|---|---|---|
| `agents` | 10 | 107 | 88 | 0.8224 | [0.7392, 0.8833] |
| `rules` | 10 | 42 | 1 | 0.0238 | [0.0042, 0.1232] |
| `single_agent` | 10 | 116 | 57 | 0.4914 | [0.4021, 0.5812] |
| `agents_no_validator` | 9 | 108 | 61 | 0.5648 | [0.4707, 0.6545] |

## Censoring

**Recovery time: 164 of 425 runs censored at 200 s.**

**Time to isolate: 155 of 425 runs censored at 200 s.**

Both counts are out of the 418 runs that completed, of 425 attempted; a crashed run has no value to censor. A censored run is stored with an empty metric cell and its flag set to 1, and the `recovery_time_s_used` and `time_to_isolate_s_used` columns of the raw table carry the substituted 200 s, so the table shows the values the tests saw. Censored runs are all tied at the maximum, which is why the tests are rank-based.

The per-run flags are in `raw_results_table.csv`.

