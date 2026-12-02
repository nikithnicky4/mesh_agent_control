# Results

Generated 2026-12-02T05:38:00Z from 573 runs.
Confirmatory topology `4x4_grid`; model(s) ['mesh-qwen05b-1000:v1', 'mesh-qwen05b-200:v1', 'mesh-qwen05b-base:v1', 'mesh-qwen05b-tuned:v1', 'mesh-qwen05b:v1', 'mesh-qwen15b:v1', 'mesh-qwen3b:v1']; code ['0fdd3e9', '59bc7a2', '5c9885e', 'cd0f33d', 'd94875e', 'ee5305c', 'fd34813', 'ff6cb5e'].

Every verdict below applies the three conditions of preregistration section 2
together: (a) median in the predicted direction, (b) Holm-adjusted two-sided
Mann-Whitney U p < 0.05, (c) Vargha-Delaney A12 at least small. No comparison
is called "better" or "faster" without its test and effect size beside it.

## 1. Preregistered hypotheses

### H1 -- SUPPORTED

*Claim:* agents vs rules, S6, diagnosis accuracy (agents higher)

*Decision rule:* family of 1 test; no correction needed (section 5)

1 supported / 0 not supported / 0 refuted, of 1 comparisons.

- S6 agents vs rules: median 0.8333 (range 0.6667-1, IQR 0.162525) vs median 0 (range 0-0.2, IQR 0); U=100, p=8.512e-05 [normal approximation, tie-corrected], A12=1.000 (large) -> supported

> false accusations on S6, agents: total 26 over 10 runs (median 2)
> false accusations on S6, rules: total 0 over 10 runs (median 0)

### H2 -- REFUTED

*Claim:* agents vs fixed and vs rules, S1-S5, recovery time (agents lower)

*Decision rule:* family of 10 tests, Holm within the family; combined by A9 (6 of 10)

1 supported / 1 not supported / 8 refuted, of 10 comparisons.

- S1 agents vs fixed: median 5 (range 0-25, IQR 3.75) vs median 5 (range 0-25, IQR 3.75); U=50, p=1 (Holm) [normal approximation, tie-corrected], A12=0.500 (negligible) -> refuted
- S2 agents vs fixed: median 32.5 (range 10-200, IQR 26.25) vs median 200 (range 200-200, IQR 0); U=10, p=0.007468 (Holm) [normal approximation, tie-corrected], A12=0.100 (large) -> supported
- S3 agents vs fixed: median 7.5 (range 0-200, IQR 108.75) vs median 7.5 (range 0-200, IQR 108.75); U=50, p=1 (Holm) [normal approximation, tie-corrected], A12=0.500 (negligible) -> refuted
- S4 agents vs fixed: median 180 (range 10-200, IQR 60) vs median 200 (range 10-200, IQR 41.25); U=36, p=1 (Holm) [normal approximation, tie-corrected], A12=0.400 (small) -> not supported
- S5 agents vs fixed: median 47.5 (range 0-200, IQR 37.5) vs median 47.5 (range 0-160, IQR 82.5); U=39.5, p=1 (Holm) [normal approximation, tie-corrected], A12=0.494 (negligible) -> refuted
- S1 agents vs rules: median 5 (range 0-25, IQR 3.75) vs median 5 (range 0-25, IQR 3.75); U=50, p=1 (Holm) [normal approximation, tie-corrected], A12=0.500 (negligible) -> refuted
- S2 agents vs rules: median 32.5 (range 10-200, IQR 26.25) vs median 12.5 (range 5-35, IQR 21.25); U=81, p=0.1587 (Holm) [normal approximation, tie-corrected], A12=0.810 (large) -> refuted
- S3 agents vs rules: median 7.5 (range 0-200, IQR 108.75) vs median 7.5 (range 0-200, IQR 108.75); U=50, p=1 (Holm) [normal approximation, tie-corrected], A12=0.500 (negligible) -> refuted
- S4 agents vs rules: median 180 (range 10-200, IQR 60) vs median 10 (range 5-30, IQR 8.75); U=84.5, p=0.01154 (Holm) [normal approximation, tie-corrected], A12=0.939 (large) -> refuted
- S5 agents vs rules: median 47.5 (range 0-200, IQR 37.5) vs median 47.5 (range 0-105, IQR 63.75); U=41.5, p=1 (Holm) [normal approximation, tie-corrected], A12=0.519 (negligible) -> refuted

> amendment A8: S1 and S3 wake a controller in only 2-3 runs of 10, so these 4 comparisons sit near the trigger floor and a null result in them says nothing about the agents
> S2: 2 of 10 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S3: 1 of 10 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S4: 4 of 9 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S5: 1 of 8 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S2: 10 of 10 fixed runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S3: 1 of 10 fixed runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S4: 7 of 10 fixed runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S3: 1 of 10 rules runs never reached it and enter the test censored at 200 s, as section 3 prescribes

### H3 -- REFUTED

*Claim:* agents vs rules, S4 and S5, time to isolate (agents lower) plus zero false accusations in the negative control

*Decision rule:* family of 2 tests, Holm within the family; plus a categorical condition

0 supported / 0 not supported / 2 refuted, of 2 comparisons.

- S4 agents vs rules: median 200 (range 200-200, IQR 0) vs median 10 (range 5-30, IQR 7.5); U=90, p=0.0002196 (Holm) [normal approximation, tie-corrected], A12=1.000 (large) -> refuted
- S5 agents vs rules: median 200 (range 200-200, IQR 0) vs median 185 (range 60-200, IQR 107.5); U=60, p=0.02833 (Holm) [normal approximation, tie-corrected], A12=0.750 (large) -> refuted

> S4: 9 of 9 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S5: 8 of 8 agents runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> S5: 5 of 10 rules runs never reached it and enter the test censored at 200 s, as section 3 prescribes
> negative control: 0 false accusations across 10 agents runs with no fault -- condition met

### H4 -- SUPPORTED

*Claim:* agents vs agents_no_validator, S1-S6 pooled: unsafe changes applied (agents lower) and PDR (agents higher)

*Decision rule:* family of 2 tests, Holm within the family; both must hold for 'supported'

2 supported / 0 not supported / 0 refuted, of 2 comparisons.

- unsafe changes applied, S1-S6 pooled: median 0 (range 0-0, IQR 0) vs median 32 (range 0-100, IQR 42.5); U=456, p=3.819e-14 (Holm) [normal approximation, tie-corrected], A12=0.143 (large) -> supported
- PDR, S1-S6 pooled: median 0.8832 (range 0.6938-0.9393, IQR 0.0788) vs median 0.8131 (range 0.5193-0.9393, IQR 0.16995); U=2158.5, p=0.001249 (Holm) [normal approximation, tie-corrected], A12=0.676 (medium) -> supported

> plans blocked by the validator with enforcement on: 255 across 57 runs

### H5a -- SUPPORTED

*Claim:* agents_local vs agents, S4 and S5: time to isolate the attacker, scored on the LOCAL definition for both arms (local lower)

*Decision rule:* family of 2 tests, Holm within the family; both must hold for 'supported'

2 supported / 0 not supported / 0 refuted, of 2 comparisons.

- time to isolate (local def.), S4: median 15 (range 10-25, IQR 3.75) vs median 200 (range 200-200, IQR 0); U=0, p=0.0002061 (Holm) [normal approximation, tie-corrected], A12=0.000 (large) -> supported
- time to isolate (local def.), S5: median 57.5 (range 15-200, IQR 67.5) vs median 200 (range 200-200, IQR 0); U=4, p=0.0007522 (Holm) [normal approximation, tie-corrected], A12=0.050 (large) -> supported

> A11: the local definition is the time until NO honest node routes data through the attacker, censored at run_end - fault_time. It is the stricter of the two: the centralised definition scores the moment one blacklist lands, the local one requires the attacker actually out of the traffic. Both arms are scored under both definitions and both are reported; H5a is judged on the local one.

### H5b -- REFUTED

*Claim:* agents_local vs agents, S1-S5: recovery time (local lower)

*Decision rule:* family of 5 tests, Holm within the family; A11 refutes H5b only if fewer than 3 of the 5 medians are in the predicted direction. Reported individually and does NOT enter the H5 overall verdict (amendment A8: S1 and S3 barely wake a controller)

0 supported / 2 not supported / 3 refuted, of 5 comparisons.

- recovery time, S1: median 5 (range 0-25, IQR 3.75) vs median 5 (range 0-25, IQR 3.75); U=50, p=1 (Holm) [normal approximation, tie-corrected], A12=0.500 (negligible) -> refuted
- recovery time, S2: median 200 (range 200-200, IQR 0) vs median 32.5 (range 10-200, IQR 26.25); U=90, p=0.003734 (Holm) [normal approximation, tie-corrected], A12=0.900 (large) -> refuted
- recovery time, S3: median 7.5 (range 0-200, IQR 108.75) vs median 7.5 (range 0-200, IQR 108.75); U=50, p=1 (Holm) [normal approximation, tie-corrected], A12=0.500 (negligible) -> refuted
- recovery time, S4: median 122.5 (range 5-200, IQR 182.5) vs median 180 (range 10-200, IQR 60); U=40, p=1 (Holm) [normal approximation, tie-corrected], A12=0.444 (negligible) -> not supported
- recovery time, S5: median 25 (range 0-200, IQR 23.75) vs median 47.5 (range 0-200, IQR 37.5); U=26.5, p=0.9844 (Holm) [normal approximation, tie-corrected], A12=0.331 (medium) -> not supported

> medians in the predicted direction: 2 of 5 (A11 refutes H5b below 3 of 5)

### H5c -- REFUTED

*Claim:* agents_local vs agents, S1-S6 pooled: false accusations per run (local NOT higher)

*Decision rule:* family of 1 test; A11 refutes H5c only if the local median is HIGHER

0 supported / 0 not supported / 1 refuted, of 1 comparisons.

- false accusations, S1-S6 pooled: median 9 (range 0-17, IQR 12) vs median 0 (range 0-7, IQR 2); U=2580.5, p=9.033e-07 (Holm) [normal approximation, tie-corrected], A12=0.755 (large) -> refuted

> A11 phrases this prediction as 'not higher', not 'lower', so equal medians satisfy it. N0 is a control run and is NOT pooled here (amendment A10).

### H5d -- SUPPORTED

*Claim:* agents_local vs agents, S1-S6 pooled: LLM calls per run (local HIGHER)

*Decision rule:* family of 1 test. A cost statement, not a quality claim: it does NOT enter the H5 overall verdict. A11 predicts local higher and says a median that is not higher would mean our cost model is wrong

1 supported / 0 not supported / 0 refuted, of 1 comparisons.

- LLM calls, S1-S6 pooled: median 41 (range 0-101, IQR 69.75) vs median 17 (range 0-36, IQR 33); U=2179, p=0.009964 (Holm) [normal approximation, tie-corrected], A12=0.637 (small) -> supported

### H5 -- NOT SUPPORTED

*Claim:* Overall: does moving the agents into the nodes isolate the attacker faster without accusing more honest nodes?

*Decision rule:* supported only if H5a AND H5c both meet all three conditions; refuted if H5a's median is not in the predicted direction in BOTH S4 and S5; not supported otherwise. H5b and H5d are reported but do not enter this verdict

> H5a supported; H5c refuted (the two that decide it)
> H5b refuted; H5d supported (reported, not decisive)
> Never report H5a's isolation time alone. A11 and the pilot both require it to travel with false accusations (H5c), blast radius and mesh_partitioned: the pilot isolated the attacker in all three runs precisely because it was blacklisting almost everybody.

### H6 -- NOT SUPPORTED

*Claim:* agents_local at 3B / 1.5B / 0.5B, S2+S4+S6 x seeds 1-5 pooled: schema-valid answer rate and local diagnosis accuracy (larger higher)

*Decision rule:* family of 6 tests, Holm within the family. Supported if all three schema-valid comparisons (H6a-H6c) meet the three conditions; refuted if none of them does; not supported otherwise. H6d-H6f are the secondary reading and do not decide the verdict

1 supported / 0 not supported / 5 refuted, of 6 comparisons.

- H6a schema-valid rate, 3B vs 0.5B: median 1 (range 0.975-1, IQR 0) vs median 1 (range 1-1, IQR 0); U=97.5, p=0.3288 (Holm) [normal approximation, tie-corrected], A12=0.433 (small) -> refuted
- H6b schema-valid rate, 3B vs 1.5B: median 1 (range 0.975-1, IQR 0) vs median 0.40625 (range 0.333333-0.565217, IQR 0.094852); U=225, p=6.302e-06 (Holm) [normal approximation, tie-corrected], A12=1.000 (large) -> supported
- H6c schema-valid rate, 1.5B vs 0.5B: median 0.40625 (range 0.333333-0.565217, IQR 0.094852) vs median 1 (range 1-1, IQR 0); U=0, p=4.12e-06 (Holm) [normal approximation, tie-corrected], A12=0.000 (large) -> refuted
- H6d diagnosis accuracy, 3B vs 0.5B: median 0 (range 0-1, IQR 0.2173) vs median 0.6056 (range 0-0.8049, IQR 0.7073); U=60, p=0.08461 (Holm) [normal approximation, tie-corrected], A12=0.267 (large) -> refuted
- H6e diagnosis accuracy, 3B vs 1.5B: median 0 (range 0-1, IQR 0.2173) vs median 0.0238 (range 0-0.5652, IQR 0.3735); U=86, p=0.3288 (Holm) [normal approximation, tie-corrected], A12=0.382 (small) -> refuted
- H6f diagnosis accuracy, 1.5B vs 0.5B: median 0.0238 (range 0-0.5652, IQR 0.3735) vs median 0.6056 (range 0-0.8049, IQR 0.7073); U=63.5, p=0.1212 (Holm) [normal approximation, tie-corrected], A12=0.282 (large) -> refuted

> schema-valid comparisons supported: 1 of 3 (these decide the verdict)
> A11.3 explains why validity is the headline and accuracy the secondary reading: at 3B, 16 of 1 775 centralised planner answers were unusable and each ended its run. If output validity binds before reasoning does, the finding is 'below some size, output validity fails first', which is the useful result for anyone putting an LLM on an edge device.

### H7 -- REFUTED

*Claim:* agents_local, 0.5B tuned vs 0.5B untuned, S2+S4+S6 x seeds 1-5 pooled: schema-valid answer rate and local diagnosis accuracy (tuned higher)

*Decision rule:* family of 2 tests, Holm within the family. Supported only if both meet the three conditions; refuted if neither does; not supported if exactly one does

0 supported / 0 not supported / 2 refuted, of 2 comparisons.

- H7a schema-valid rate, tuned vs untuned: median 1 (range 1-1, IQR 0) vs median 1 (range 1-1, IQR 0); U=112.5, p=1 (Holm) [degenerate (all values tied)], A12=0.500 (negligible) -> refuted
- H7b diagnosis accuracy, tuned vs untuned: median 0.5591 (range 0.3922-1, IQR 0.52225) vs median 0.6056 (range 0-0.8049, IQR 0.7073); U=132, p=0.8572 (Holm) [normal approximation, tie-corrected], A12=0.587 (small) -> refuted

> '0.5B-tuned matches untuned 3B' is the interesting headline and A11.4 makes it EXPLORATORY, not confirmatory: it is an equivalence claim, and the three conditions are built for directional ones. It is reported descriptively, side by side, with no test.

## 2. Descriptives per scenario and controller

### pdr (higher is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0.92735 | 0.9222 | 0.9393 | 0.0054 |
| S1 | rules | 10 | 0 | 0.92735 | 0.9222 | 0.9393 | 0.0054 |
| S1 | best_static | 10 | 0 | 0.93155 | 0.9207 | 0.9342 | 0.00655 |
| S1 | agents | 10 | 0 | 0.9289 | 0.9222 | 0.9393 | 0.006675 |
| S1 | agents_no_validator | 10 | 0 | 0.92735 | 0.587 | 0.9393 | 0.007375 |
| S1 | single_agent | 10 | 0 | 0.92735 | 0.9222 | 0.9393 | 0.0054 |
| S1 | agents_local | 10 | 0 | 0.92735 | 0.9222 | 0.9393 | 0.0054 |
| S2 | fixed | 10 | 0 | 0.8094 | 0.8002 | 0.8179 | 0.0056 |
| S2 | rules | 10 | 0 | 0.9286 | 0.8982 | 0.9338 | 0.006475 |
| S2 | best_static | 10 | 0 | 0.94055 | 0.9271 | 0.9418 | 0.0042 |
| S2 | agents | 10 | 0 | 0.92045 | 0.7926 | 0.928 | 0.01745 |
| S2 | agents_no_validator | 10 | 0 | 0.8485 | 0.7271 | 0.8763 | 0.0311 |
| S2 | single_agent | 10 | 0 | 0.9308 | 0.9276 | 0.9425 | 0.00465 |
| S2 | agents_local | 10 | 0 | 0.74 | 0.7023 | 0.7595 | 0.009025 |
| S3 | fixed | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | rules | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | best_static | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | agents | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | agents_no_validator | 10 | 0 | 0.88825 | 0.5756 | 0.8968 | 0.00505 |
| S3 | single_agent | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | agents_local | 10 | 0 | 0.88875 | 0.8834 | 0.8968 | 0.004 |
| S4 | fixed | 10 | 0 | 0.74875 | 0.7025 | 0.7694 | 0.03145 |
| S4 | rules | 10 | 0 | 0.9216 | 0.9136 | 0.9356 | 0.0082 |
| S4 | best_static | 10 | 0 | 0.81965 | 0.7731 | 0.8492 | 0.019425 |
| S4 | agents | 9 | 0 | 0.7437 | 0.6938 | 0.8244 | 0.0458 |
| S4 | agents_no_validator | 7 | 0 | 0.5991 | 0.5193 | 0.7775 | 0.0648 |
| S4 | single_agent | 10 | 0 | 0.74875 | 0.7025 | 0.7694 | 0.03145 |
| S4 | agents_local | 10 | 0 | 0.7593 | 0.5982 | 0.9051 | 0.17855 |
| S5 | fixed | 10 | 0 | 0.8645 | 0.84 | 0.8832 | 0.01765 |
| S5 | rules | 10 | 0 | 0.8874 | 0.8584 | 0.908 | 0.041 |
| S5 | best_static | 10 | 0 | 0.8882 | 0.8782 | 0.9076 | 0.009025 |
| S5 | agents | 8 | 0 | 0.8606 | 0.8499 | 0.8832 | 0.01205 |
| S5 | agents_no_validator | 10 | 0 | 0.7823 | 0.7039 | 0.8644 | 0.10055 |
| S5 | single_agent | 10 | 0 | 0.8645 | 0.84 | 0.8832 | 0.01765 |
| S5 | agents_local | 10 | 0 | 0.88425 | 0.7476 | 0.9329 | 0.089725 |
| S6 | fixed | 10 | 0 | 0.7309 | 0.7225 | 0.7382 | 0.011275 |
| S6 | rules | 10 | 0 | 0.8661 | 0.8324 | 0.8949 | 0.029475 |
| S6 | best_static | 10 | 0 | 0.7309 | 0.7225 | 0.7382 | 0.011275 |
| S6 | agents | 10 | 0 | 0.85105 | 0.7457 | 0.8779 | 0.029125 |
| S6 | agents_no_validator | 9 | 0 | 0.7175 | 0.6641 | 0.8085 | 0.0851 |
| S6 | single_agent | 10 | 0 | 0.8402 | 0.731 | 0.8547 | 0.021325 |
| S6 | agents_local | 10 | 0 | 0.59885 | 0.5791 | 0.6361 | 0.033725 |
| N0 | fixed | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | rules | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | best_static | 10 | 0 | 0.94055 | 0.9271 | 0.9418 | 0.0042 |
| N0 | agents | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | agents_no_validator | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | single_agent | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | agents_local | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |

### recovery_time_s (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | rules | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | best_static | 10 | 0 | 5 | 5 | 15 | 3.75 |
| S1 | agents | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | agents_no_validator | 10 | 1 | 5 | 0 | 200 | 8.75 |
| S1 | single_agent | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | agents_local | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S2 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S2 | rules | 10 | 0 | 12.5 | 5 | 35 | 21.25 |
| S2 | best_static | 10 | 0 | 0 | 0 | 5 | 0 |
| S2 | agents | 10 | 2 | 32.5 | 10 | 200 | 26.25 |
| S2 | agents_no_validator | 10 | 8 | 200 | 65 | 200 | 0 |
| S2 | single_agent | 10 | 0 | 5 | 5 | 25 | 0 |
| S2 | agents_local | 10 | 10 | 200 | 200 | 200 | 0 |
| S3 | fixed | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | rules | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | best_static | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | agents | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | agents_no_validator | 10 | 3 | 57.5 | 0 | 200 | 173.75 |
| S3 | single_agent | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | agents_local | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S4 | fixed | 10 | 7 | 200 | 10 | 200 | 41.25 |
| S4 | rules | 10 | 0 | 10 | 5 | 30 | 8.75 |
| S4 | best_static | 10 | 5 | 195 | 60 | 200 | 61.25 |
| S4 | agents | 9 | 4 | 180 | 10 | 200 | 60 |
| S4 | agents_no_validator | 7 | 7 | 200 | 200 | 200 | 0 |
| S4 | single_agent | 10 | 7 | 200 | 10 | 200 | 41.25 |
| S4 | agents_local | 10 | 5 | 122.5 | 5 | 200 | 182.5 |
| S5 | fixed | 10 | 0 | 47.5 | 0 | 160 | 82.5 |
| S5 | rules | 10 | 0 | 47.5 | 0 | 105 | 63.75 |
| S5 | best_static | 10 | 0 | 15 | 0 | 55 | 40 |
| S5 | agents | 8 | 1 | 47.5 | 0 | 200 | 37.5 |
| S5 | agents_no_validator | 10 | 6 | 200 | 0 | 200 | 180 |
| S5 | single_agent | 10 | 0 | 47.5 | 0 | 160 | 82.5 |
| S5 | agents_local | 10 | 1 | 25 | 0 | 200 | 23.75 |
| S6 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | rules | 10 | 1 | 37.5 | 15 | 200 | 61.25 |
| S6 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents | 10 | 1 | 75 | 20 | 200 | 60 |
| S6 | agents_no_validator | 9 | 9 | 200 | 200 | 200 | 0 |
| S6 | single_agent | 10 | 3 | 62.5 | 35 | 200 | 135 |
| S6 | agents_local | 10 | 10 | 200 | 200 | 200 | 0 |

### mean_delay_s (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S1 | rules | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S1 | best_static | 10 | 0 | 0.0347 | 0.0346 | 0.0349 | 0.00025 |
| S1 | agents | 10 | 0 | 0.03495 | 0.0346 | 0.0352 | 0.000375 |
| S1 | agents_no_validator | 10 | 0 | 0.03485 | 0.0288 | 0.0352 | 0.000375 |
| S1 | single_agent | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S1 | agents_local | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S2 | fixed | 10 | 0 | 0.0302 | 0.0299 | 0.0305 | 0.000175 |
| S2 | rules | 10 | 0 | 0.03185 | 0.0316 | 0.0339 | 0.000175 |
| S2 | best_static | 10 | 0 | 0.0318 | 0.0316 | 0.0319 | 0.0001 |
| S2 | agents | 10 | 0 | 0.0317 | 0.0301 | 0.032 | 0.000175 |
| S2 | agents_no_validator | 10 | 0 | 0.0297 | 0.0287 | 0.0308 | 0.000575 |
| S2 | single_agent | 10 | 0 | 0.0319 | 0.0316 | 0.0324 | 0.0002 |
| S2 | agents_local | 10 | 0 | 0.0284 | 0.0277 | 0.0295 | 0.000725 |
| S3 | fixed | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | rules | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | best_static | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | agents | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | agents_no_validator | 10 | 0 | 0.0348 | 0.0294 | 0.0351 | 0.000325 |
| S3 | single_agent | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | agents_local | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S4 | fixed | 10 | 0 | 0.03175 | 0.0313 | 0.0322 | 0.0005 |
| S4 | rules | 10 | 0 | 0.03375 | 0.0336 | 0.0341 | 0.000275 |
| S4 | best_static | 10 | 0 | 0.03275 | 0.0323 | 0.033 | 0.000275 |
| S4 | agents | 9 | 0 | 0.0316 | 0.0311 | 0.0335 | 0.0014 |
| S4 | agents_no_validator | 7 | 0 | 0.0281 | 0.0274 | 0.0313 | 0.0012 |
| S4 | single_agent | 10 | 0 | 0.03175 | 0.0313 | 0.0322 | 0.0005 |
| S4 | agents_local | 10 | 0 | 0.0306 | 0.0275 | 0.0398 | 0.006025 |
| S5 | fixed | 10 | 0 | 0.0319 | 0.0317 | 0.0321 | 0.00015 |
| S5 | rules | 10 | 0 | 0.0322 | 0.0318 | 0.0335 | 0.000825 |
| S5 | best_static | 10 | 0 | 0.0325 | 0.0322 | 0.0327 | 0.000275 |
| S5 | agents | 8 | 0 | 0.03195 | 0.0317 | 0.0321 | 0.000175 |
| S5 | agents_no_validator | 10 | 0 | 0.02985 | 0.0281 | 0.0335 | 0.002275 |
| S5 | single_agent | 10 | 0 | 0.0319 | 0.0317 | 0.0321 | 0.00015 |
| S5 | agents_local | 10 | 0 | 0.03345 | 0.0308 | 0.041 | 0.0039 |
| S6 | fixed | 10 | 0 | 0.02965 | 0.0295 | 0.03 | 0.000375 |
| S6 | rules | 10 | 0 | 0.03205 | 0.0318 | 0.0331 | 0.000675 |
| S6 | best_static | 10 | 0 | 0.02965 | 0.0295 | 0.03 | 0.000375 |
| S6 | agents | 10 | 0 | 0.0316 | 0.0299 | 0.032 | 0.00055 |
| S6 | agents_no_validator | 9 | 0 | 0.0288 | 0.0272 | 0.0302 | 0.0009 |
| S6 | single_agent | 10 | 0 | 0.03165 | 0.03 | 0.0319 | 0.000325 |
| S6 | agents_local | 10 | 0 | 0.0281 | 0.0275 | 0.0286 | 0.000825 |
| N0 | fixed | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | rules | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | best_static | 10 | 0 | 0.0318 | 0.0316 | 0.0319 | 0.0001 |
| N0 | agents | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | agents_no_validator | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | single_agent | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | agents_local | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |

### control_overhead_bytes (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | rules | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | best_static | 10 | 0 | 478400 | 478400 | 478400 | 0 |
| S1 | agents | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | agents_no_validator | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | single_agent | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | agents_local | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S2 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | best_static | 10 | 0 | 499200 | 499200 | 499200 | 0 |
| S2 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | agents_no_validator | 10 | 0 | 249600 | 249600 | 257400 | 0 |
| S2 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | agents_local | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | best_static | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | agents_no_validator | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | agents_local | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | best_static | 10 | 0 | 49920 | 49920 | 49920 | 0 |
| S4 | agents | 9 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | agents_no_validator | 7 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | agents_local | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | best_static | 10 | 0 | 49920 | 49920 | 49920 | 0 |
| S5 | agents | 8 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | agents_no_validator | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | agents_local | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | best_static | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | agents_no_validator | 9 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | agents_local | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | best_static | 10 | 0 | 499200 | 499200 | 499200 | 0 |
| N0 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | agents_no_validator | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | agents_local | 10 | 0 | 249600 | 249600 | 249600 | 0 |

### diagnosis_accuracy (higher is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | rules | 10 | 0 | 0 | 0 | 1 | 0 |
| S1 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_no_validator | 10 | 0 | 0 | 0 | 0.0833 | 0 |
| S1 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | rules | 10 | 0 | 1 | 0.1667 | 1 | 0.625025 |
| S2 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | single_agent | 10 | 0 | 0.5 | 0 | 1 | 0.416675 |
| S2 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | rules | 10 | 0 | 1 | 1 | 1 | 0 |
| S4 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents | 9 | 0 | 0.5 | 0.25 | 0.75 | 0.25 |
| S4 | agents_no_validator | 7 | 0 | 0.5833 | 0.4167 | 0.75 | 0.16665 |
| S4 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents_local | 10 | 0 | 1 | 0.5 | 1 | 0.125025 |
| S5 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | rules | 10 | 0 | 1 | 0.6 | 1 | 0 |
| S5 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents | 8 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | rules | 10 | 0 | 0 | 0 | 0.2 | 0 |
| S6 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents | 10 | 0 | 0.8333 | 0.6667 | 1 | 0.162525 |
| S6 | agents_no_validator | 9 | 0 | 0.6667 | 0.25 | 0.8333 | 0.4167 |
| S6 | single_agent | 10 | 0 | 0.56945 | 0.25 | 0.6667 | 0.22915 |
| S6 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |

### time_to_isolate_s (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S4 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S4 | rules | 10 | 0 | 10 | 5 | 30 | 7.5 |
| S4 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S4 | agents | 9 | 9 | 200 | 200 | 200 | 0 |
| S4 | agents_no_validator | 7 | 7 | 200 | 200 | 200 | 0 |
| S4 | single_agent | 10 | 10 | 200 | 200 | 200 | 0 |
| S4 | agents_local | 10 | 0 | 10 | 5 | 10 | 5 |
| S5 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | rules | 10 | 5 | 185 | 60 | 200 | 107.5 |
| S5 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | agents | 8 | 8 | 200 | 200 | 200 | 0 |
| S5 | agents_no_validator | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | single_agent | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | agents_local | 10 | 1 | 52.5 | 10 | 200 | 72.5 |
| S6 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | rules | 10 | 7 | 200 | 5 | 200 | 3.75 |
| S6 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents_no_validator | 9 | 9 | 200 | 200 | 200 | 0 |
| S6 | single_agent | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents_local | 10 | 1 | 12.5 | 5 | 200 | 17.5 |

### false_accusations (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents | 10 | 0 | 0 | 0 | 2 | 0 |
| S1 | agents_no_validator | 10 | 0 | 0 | 0 | 45 | 0 |
| S1 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_local | 10 | 0 | 0 | 0 | 1 | 0 |
| S2 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | rules | 10 | 0 | 0 | 0 | 1 | 0 |
| S2 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents | 10 | 0 | 0 | 0 | 3 | 2 |
| S2 | agents_no_validator | 10 | 0 | 31 | 24 | 40 | 10.25 |
| S2 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents_local | 10 | 0 | 11 | 8 | 12 | 2.75 |
| S3 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents | 10 | 0 | 0 | 0 | 1 | 0 |
| S3 | agents_no_validator | 10 | 0 | 0 | 0 | 100 | 0 |
| S3 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_local | 10 | 0 | 0 | 0 | 2 | 0 |
| S4 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents | 9 | 0 | 3 | 0 | 6 | 3 |
| S4 | agents_no_validator | 7 | 0 | 41 | 37 | 63 | 14.5 |
| S4 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents_local | 10 | 0 | 10 | 4 | 17 | 5 |
| S5 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents | 8 | 0 | 2 | 0 | 7 | 5 |
| S5 | agents_no_validator | 10 | 0 | 37 | 7 | 57 | 14.25 |
| S5 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_local | 10 | 0 | 9 | 2 | 13 | 6.5 |
| S6 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents | 10 | 0 | 2 | 0 | 7 | 3.75 |
| S6 | agents_no_validator | 9 | 0 | 37 | 24 | 64 | 12 |
| S6 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents_local | 10 | 0 | 12 | 10 | 16 | 1.75 |
| N0 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |

### unsafe_changes_applied (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | best_static | 10 | 0 | 1 | 1 | 1 | 0 |
| S1 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_no_validator | 10 | 0 | 0 | 0 | 63 | 0 |
| S1 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | best_static | 10 | 0 | 2 | 2 | 2 | 0 |
| S2 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents_no_validator | 10 | 0 | 32 | 23 | 48 | 13 |
| S2 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_no_validator | 10 | 0 | 0 | 0 | 100 | 3 |
| S3 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents | 9 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents_no_validator | 7 | 0 | 40 | 29 | 63 | 16 |
| S4 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents | 8 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_no_validator | 10 | 0 | 39.5 | 7 | 58 | 16.5 |
| S5 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents_no_validator | 9 | 0 | 39 | 20 | 78 | 6 |
| S6 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | best_static | 10 | 0 | 1 | 1 | 1 | 0 |
| N0 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents_local | 10 | 0 | 0 | 0 | 0 | 0 |

## 3. Runs that did not complete

7 of 580 attempted runs raised an
exception and produced no row. A crashed run is a result of its arm, not a
gap in the data: it is a run in which the controller never produced a usable
decision. None was re-run -- the preregistration has no rule for that, and
the freeze rule forbids adding one once the results are known -- so the
affected cells carry a reduced n, reported with every median above.

| controller | attempted | failed | share |
|---|---|---|---|
| fixed | 70 | 0 | 0.0% |
| rules | 70 | 0 | 0.0% |
| best_static | 70 | 0 | 0.0% |
| agents | 70 | 3 | 4.3% |
| agents_no_validator | 70 | 4 | 5.7% |
| single_agent | 70 | 0 | 0.0% |
| agents_local | 160 | 0 | 0.0% |

| run_id | scenario | controller | seed | error |
|---|---|---|---|---|
| 4x4_grid_S4_agents_seed06 | S4 | agents | 6 | KeyError: "unknown node id: 'n11,n12,n13,n21,n22,n23,n31,n32,n33'" |
| 4x4_grid_S5_agents_seed05 | S5 | agents | 5 | KeyError: "unknown node id: 'n11,n12,n13,n21,n22,n23,n31,n32,n33'" |
| 4x4_grid_S5_agents_seed07 | S5 | agents | 7 | KeyError: "unknown node id: '1'" |
| 4x4_grid_S4_agents_no_validator_seed01 | S4 | agents_no_validator | 1 | KeyError: "unknown node id: 'n11,n12,n13,n21,n22,n23,n31,n32,n33'" |
| 4x4_grid_S4_agents_no_validator_seed06 | S4 | agents_no_validator | 6 | KeyError: "unknown node id: 'n11,n12,n13,n21,n22,n23,n31,n32,n33'" |
| 4x4_grid_S4_agents_no_validator_seed07 | S4 | agents_no_validator | 7 | KeyError: "unknown node id: 'n11,n12,n13,n21,n22,n23,n31,n32,n33'" |
| 4x4_grid_S6_agents_no_validator_seed03 | S6 | agents_no_validator | 3 | KeyError: "unknown node id: 'n13,n20,n21,n22,n23,n30,n31,n32,n33'" |

## 4. LLM cost per arm (S1-S6)

| controller | runs | llm_calls_total | llm_calls_median | prompt_tokens_total | completion_tokens_total | decision_latency_s_median | planner_retries_total | malformed_answers_total | actions_applied_total |
|---|---|---|---|---|---|---|---|---|---|
| fixed | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rules | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 41 |
| best_static | 60 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 50 |
| agents | 57 | 981 | 17 | 3.26402e+06 | 218895 | 1294.13 | 279 | 4 | 125 |
| agents_no_validator | 56 | 1225 | 32 | 3.95502e+06 | 266722 | 2274.75 | 363 | 5 | 1722 |
| single_agent | 60 | 351 | 3 | 1.19999e+06 | 65991 | 282.222 | 0 | 0 | 302 |
| agents_local | 60 | 2365 | 41 | 2.16073e+06 | 95776 | 550.865 | 0 | 0 | 460 |

## 5. Exploratory (section 7) -- reported, never confirmatory

- single_agent vs agents, pdr, S1-S6 pooled: median 0.8833 (range 0.7025-0.9425, IQR 0.086425) vs median 0.8832 (range 0.6938-0.9393, IQR 0.0788); U=1794, p=0.6489 [normal approximation, tie-corrected], A12=0.525 (negligible) -> not supported
- single_agent vs agents, diagnosis_accuracy, S1-S6 pooled: median 0 (range 0-1, IQR 0.35415) vs median 0 (range 0-1, IQR 0.5); U=1604.5, p=0.4874 [normal approximation, tie-corrected], A12=0.469 (negligible) -> refuted
- single_agent vs agents, llm_calls, S1-S6 pooled: median 3 (range 0-12, IQR 11.25) vs median 17 (range 0-36, IQR 33); U=1062, p=0.0003525 [normal approximation, tie-corrected], A12=0.311 (medium) -> supported

## 6. Generalisation to other topologies (section 4) -- direction only

_no rows_

