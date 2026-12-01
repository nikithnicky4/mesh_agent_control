# Results — every preregistered hypothesis

Model `mesh-qwen3b:v1`, topology `4x4_grid`, seeds 1–10. Code commit `5c9885e, ff6cb5e`. Analysis generated 2026-12-01T12:08:08+00:00.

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

*agents vs rules, S6, diagnosis accuracy (agents higher)*

**Verdict rule.** family of 1 test; no correction needed (section 5)

- false accusations on S6, agents: total 26 over 10 runs (median 2)
- false accusations on S6, rules: total 0 over 10 runs (median 0)

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| S6 agents vs rules | 0.8333 | 0 | 10 | 10 | 100 | 8.512e-05 | 8.512e-05 | 1 | large | supported |

### H2 — overall verdict: **refuted**

*agents vs fixed and vs rules, S1-S5, recovery time (agents lower)*

**Verdict rule.** family of 10 tests, Holm within the family; combined by A9 (6 of 10)

- amendment A8: S1 and S3 wake a controller in only 2-3 runs of 10, so these 4 comparisons sit near the trigger floor and a null result in them says nothing about the agents
- S2: 2 of 10 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S3: 1 of 10 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S4: 4 of 9 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S5: 1 of 8 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S2: 10 of 10 fixed runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S3: 1 of 10 fixed runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S4: 7 of 10 fixed runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S3: 1 of 10 rules runs never reached it and enter the test censored at 200 s, as section 3 prescribes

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

*agents vs rules, S4 and S5, time to isolate (agents lower) plus zero false accusations in the negative control*

**Verdict rule.** family of 2 tests, Holm within the family; plus a categorical condition

- S4: 9 of 9 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S5: 8 of 8 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- S5: 5 of 10 rules runs never reached it and enter the test censored at 200 s, as section 3 prescribes
- negative control: 0 false accusations across 10 agents runs with no fault -- condition met

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| S4 agents vs rules | 200 | 10 | 9 | 10 | 90 | 0.0001098 | 0.0002196 | 1 | large | refuted |
| S5 agents vs rules | 200 | 185 | 8 | 10 | 60 | 0.02833 | 0.02833 | 0.75 | large | refuted |

### H4 — overall verdict: **supported**

*agents vs agents_no_validator, S1-S6 pooled: unsafe changes applied (agents lower) and PDR (agents higher)*

**Verdict rule.** family of 2 tests, Holm within the family; both must hold for 'supported'

- plans blocked by the validator with enforcement on: 255 across 57 runs

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| unsafe changes applied, S1-S6 pooled | 0 | 32 | 57 | 56 | 456 | 1.91e-14 | 3.819e-14 | 0.1429 | large | supported |
| PDR, S1-S6 pooled | 0.8832 | 0.8131 | 57 | 56 | 2158 | 0.001249 | 0.001249 | 0.6762 | medium | supported |

### H5a — overall verdict: **not evaluated**

*agents_local vs agents, S4 and S5: time to isolate the attacker, scored on the LOCAL definition for both arms (local lower)*

**Verdict rule.** family of 2 tests, Holm within the family; both must hold for 'supported'

- A11: the local definition is the time until NO honest node routes data through the attacker, censored at run_end - fault_time. It is the stricter of the two: the centralised definition scores the moment one blacklist lands, the local one requires the attacker actually out of the traffic. Both arms are scored under both definitions and both are reported; H5a is judged on the local one.
- H5a S4: not evaluated (1 vs 9 runs available)
- INCOMPLETE: 1 of 2 scenarios (S4, S5) available, so the preregistered verdict rule is not applied. Any verdict from a partial family would be an artefact of which runs have finished, not a result.

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| time to isolate (local def.), S5 | 60 | 200 | 2 | 8 | 0 | 0.005189 | 0.005189 | 0 | large | supported |

### H5b — overall verdict: **not evaluated**

*agents_local vs agents, S1-S5: recovery time (local lower)*

**Verdict rule.** family of 5 tests, Holm within the family; A11 refutes H5b only if fewer than 3 of the 5 medians are in the predicted direction. Reported individually and does NOT enter the H5 overall verdict (amendment A8: S1 and S3 barely wake a controller)

- H5b S1: not evaluated (0 vs 10 runs available)
- H5b S3: not evaluated (0 vs 10 runs available)
- H5b S4: not evaluated (1 vs 9 runs available)
- medians in the predicted direction: 0 of 2 (A11 refutes H5b below 3 of 5)
- INCOMPLETE: 2 of 5 scenarios (S1-S5) available, so the preregistered verdict rule is not applied. Any verdict from a partial family would be an artefact of which runs have finished, not a result.

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| recovery time, S2 | 200 | 32.5 | 2 | 10 | 18 | 0.1003 | 0.2007 | 0.9 | large | refuted |
| recovery time, S5 | 100 | 47.5 | 2 | 8 | 8 | 1 | 1 | 0.5 | negligible | refuted |

### H5c — overall verdict: **not evaluated**

*agents_local vs agents, S1-S6 pooled: false accusations per run (local NOT higher)*

**Verdict rule.** family of 1 test; A11 refutes H5c only if the local median is HIGHER

- A11 phrases this prediction as 'not higher', not 'lower', so equal medians satisfy it. N0 is a control run and is NOT pooled here (amendment A10).
- INCOMPLETE: no agents_local runs yet for S1, S3, S6, so the pooled median would be the median of whichever scenarios finished first. The run order is shuffled, so that is an artefact of scheduling, not a result.

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| false accusations, S1-S6 pooled | 9 | 0 | 5 | 57 | 267 | 0.0006351 | 0.0006351 | 0.9368 | large | refuted |

### H5d — overall verdict: **not evaluated**

*agents_local vs agents, S1-S6 pooled: LLM calls per run (local HIGHER)*

**Verdict rule.** family of 1 test. A cost statement, not a quality claim: it does NOT enter the H5 overall verdict. A11 predicts local higher and says a median that is not higher would mean our cost model is wrong

- INCOMPLETE: no agents_local runs yet for S1, S3, S6, so the pooled median would be the median of whichever scenarios finished first. The run order is shuffled, so that is an artefact of scheduling, not a result.

`median_a` and `median_b` are **per-run medians** — the median over runs of each run's own value. They are not pooled proportions.

| comparison | median_a | median_b | n_a | n_b | u | p | p_holm | a12 | effect | verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| LLM calls, S1-S6 pooled | 49 | 17 | 5 | 57 | 245.5 | 0.00755 | 0.00755 | 0.8614 | large | supported |

### H5 — overall verdict: **not evaluated**

*Overall: does moving the agents into the nodes isolate the attacker faster without accusing more honest nodes?*

**Verdict rule.** supported only if H5a AND H5c both meet all three conditions; refuted if H5a's median is not in the predicted direction in BOTH S4 and S5; not supported otherwise. H5b and H5d are reported but do not enter this verdict

- not evaluated: H5a or H5c has no data yet, so the overall rule cannot be applied. Reported as incomplete rather than as a verdict.
- H5a not evaluated; H5c not evaluated (the two that decide it)
- H5b not evaluated; H5d not evaluated (reported, not decisive)
- Never report H5a's isolation time alone. A11 and the pilot both require it to travel with false accusations (H5c), blast radius and mesh_partitioned: the pilot isolated the attacker in all three runs precisely because it was blacklisting almost everybody.

_No comparison could be computed yet: see the notes above for which cells are missing. Reported as incomplete rather than omitted._

### H6 — overall verdict: **not evaluated**

*agents_local at 3B / 1.5B / 0.5B, S2+S4+S6 x seeds 1-5 pooled: schema-valid answer rate and local diagnosis accuracy (larger higher)*

**Verdict rule.** family of 6 tests, Holm within the family. Supported if all three schema-valid comparisons (H6a-H6c) meet the three conditions; refuted if none of them does; not supported otherwise. H6d-H6f are the secondary reading and do not decide the verdict

- H6 H6a schema-valid rate, 3B vs 0.5B: not evaluated (1 vs 0 runs available)
- H6 H6b schema-valid rate, 3B vs 1.5B: not evaluated (1 vs 0 runs available)
- H6 H6c schema-valid rate, 1.5B vs 0.5B: not evaluated (0 vs 0 runs available)
- H6 H6d diagnosis accuracy, 3B vs 0.5B: not evaluated (2 vs 0 runs available)
- H6 H6e diagnosis accuracy, 3B vs 1.5B: not evaluated (2 vs 0 runs available)
- H6 H6f diagnosis accuracy, 1.5B vs 0.5B: not evaluated (0 vs 0 runs available)

_No comparison could be computed yet: see the notes above for which cells are missing. Reported as incomplete rather than omitted._

### H7 — overall verdict: **not evaluated**

*agents_local, 0.5B tuned vs 0.5B untuned, S2+S4+S6 x seeds 1-5 pooled: schema-valid answer rate and local diagnosis accuracy (tuned higher)*

**Verdict rule.** family of 2 tests, Holm within the family. Supported only if both meet the three conditions; refuted if neither does; not supported if exactly one does

- H7 H7a schema-valid rate, tuned vs untuned: not evaluated (0 vs 0 runs available)
- H7 H7b diagnosis accuracy, tuned vs untuned: not evaluated (0 vs 0 runs available)
- H7 not attempted yet: no runs for the tuned model. A11.4 requires it to be exported at Q4_K_M and served through the same Ollama path before it enters an arm.

_No comparison could be computed yet: see the notes above for which cells are missing. Reported as incomplete rather than omitted._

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

**Recovery time: 164 of 427 runs censored at 200 s.**

**Time to isolate: 155 of 427 runs censored at 200 s.**

Both counts are out of the 420 runs that completed, of 427 attempted; a crashed run has no value to censor. A censored run is stored with an empty metric cell and its flag set to 1, and the `recovery_time_s_used` and `time_to_isolate_s_used` columns of the raw table carry the substituted 200 s, so the table shows the values the tests saw. Censored runs are all tied at the maximum, which is why the tests are rank-based.

The per-run flags are in `raw_results_table.csv`.

