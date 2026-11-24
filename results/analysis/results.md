# Results

Generated 2026-11-24T08:55:24Z from 413 runs.
Confirmatory topology `4x4_grid`; model(s) ['mesh-qwen3b:v1']; code ['ff6cb5e'].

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
| S2 | fixed | 10 | 0 | 0.8094 | 0.8002 | 0.8179 | 0.0056 |
| S2 | rules | 10 | 0 | 0.9286 | 0.8982 | 0.9338 | 0.006475 |
| S2 | best_static | 10 | 0 | 0.94055 | 0.9271 | 0.9418 | 0.0042 |
| S2 | agents | 10 | 0 | 0.92045 | 0.7926 | 0.928 | 0.01745 |
| S2 | agents_no_validator | 10 | 0 | 0.8485 | 0.7271 | 0.8763 | 0.0311 |
| S2 | single_agent | 10 | 0 | 0.9308 | 0.9276 | 0.9425 | 0.00465 |
| S3 | fixed | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | rules | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | best_static | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | agents | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S3 | agents_no_validator | 10 | 0 | 0.88825 | 0.5756 | 0.8968 | 0.00505 |
| S3 | single_agent | 10 | 0 | 0.88825 | 0.8834 | 0.8968 | 0.004 |
| S4 | fixed | 10 | 0 | 0.74875 | 0.7025 | 0.7694 | 0.03145 |
| S4 | rules | 10 | 0 | 0.9216 | 0.9136 | 0.9356 | 0.0082 |
| S4 | best_static | 10 | 0 | 0.81965 | 0.7731 | 0.8492 | 0.019425 |
| S4 | agents | 9 | 0 | 0.7437 | 0.6938 | 0.8244 | 0.0458 |
| S4 | agents_no_validator | 7 | 0 | 0.5991 | 0.5193 | 0.7775 | 0.0648 |
| S4 | single_agent | 10 | 0 | 0.74875 | 0.7025 | 0.7694 | 0.03145 |
| S5 | fixed | 10 | 0 | 0.8645 | 0.84 | 0.8832 | 0.01765 |
| S5 | rules | 10 | 0 | 0.8874 | 0.8584 | 0.908 | 0.041 |
| S5 | best_static | 10 | 0 | 0.8882 | 0.8782 | 0.9076 | 0.009025 |
| S5 | agents | 8 | 0 | 0.8606 | 0.8499 | 0.8832 | 0.01205 |
| S5 | agents_no_validator | 10 | 0 | 0.7823 | 0.7039 | 0.8644 | 0.10055 |
| S5 | single_agent | 10 | 0 | 0.8645 | 0.84 | 0.8832 | 0.01765 |
| S6 | fixed | 10 | 0 | 0.7309 | 0.7225 | 0.7382 | 0.011275 |
| S6 | rules | 10 | 0 | 0.8661 | 0.8324 | 0.8949 | 0.029475 |
| S6 | best_static | 10 | 0 | 0.7309 | 0.7225 | 0.7382 | 0.011275 |
| S6 | agents | 10 | 0 | 0.85105 | 0.7457 | 0.8779 | 0.029125 |
| S6 | agents_no_validator | 9 | 0 | 0.7175 | 0.6641 | 0.8085 | 0.0851 |
| S6 | single_agent | 10 | 0 | 0.8402 | 0.731 | 0.8547 | 0.021325 |
| N0 | fixed | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | rules | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | best_static | 10 | 0 | 0.94055 | 0.9271 | 0.9418 | 0.0042 |
| N0 | agents | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | agents_no_validator | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |
| N0 | single_agent | 10 | 0 | 0.93585 | 0.9329 | 0.9409 | 0.0051 |

### recovery_time_s (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | rules | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | best_static | 10 | 0 | 5 | 5 | 15 | 3.75 |
| S1 | agents | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S1 | agents_no_validator | 10 | 1 | 5 | 0 | 200 | 8.75 |
| S1 | single_agent | 10 | 0 | 5 | 0 | 25 | 3.75 |
| S2 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S2 | rules | 10 | 0 | 12.5 | 5 | 35 | 21.25 |
| S2 | best_static | 10 | 0 | 0 | 0 | 5 | 0 |
| S2 | agents | 10 | 2 | 32.5 | 10 | 200 | 26.25 |
| S2 | agents_no_validator | 10 | 8 | 200 | 65 | 200 | 0 |
| S2 | single_agent | 10 | 0 | 5 | 5 | 25 | 0 |
| S3 | fixed | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | rules | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | best_static | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | agents | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S3 | agents_no_validator | 10 | 3 | 57.5 | 0 | 200 | 173.75 |
| S3 | single_agent | 10 | 1 | 7.5 | 0 | 200 | 108.75 |
| S4 | fixed | 10 | 7 | 200 | 10 | 200 | 41.25 |
| S4 | rules | 10 | 0 | 10 | 5 | 30 | 8.75 |
| S4 | best_static | 10 | 5 | 195 | 60 | 200 | 61.25 |
| S4 | agents | 9 | 4 | 180 | 10 | 200 | 60 |
| S4 | agents_no_validator | 7 | 7 | 200 | 200 | 200 | 0 |
| S4 | single_agent | 10 | 7 | 200 | 10 | 200 | 41.25 |
| S5 | fixed | 10 | 0 | 47.5 | 0 | 160 | 82.5 |
| S5 | rules | 10 | 0 | 47.5 | 0 | 105 | 63.75 |
| S5 | best_static | 10 | 0 | 15 | 0 | 55 | 40 |
| S5 | agents | 8 | 1 | 47.5 | 0 | 200 | 37.5 |
| S5 | agents_no_validator | 10 | 6 | 200 | 0 | 200 | 180 |
| S5 | single_agent | 10 | 0 | 47.5 | 0 | 160 | 82.5 |
| S6 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | rules | 10 | 1 | 37.5 | 15 | 200 | 61.25 |
| S6 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents | 10 | 1 | 75 | 20 | 200 | 60 |
| S6 | agents_no_validator | 9 | 9 | 200 | 200 | 200 | 0 |
| S6 | single_agent | 10 | 3 | 62.5 | 35 | 200 | 135 |

### mean_delay_s (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S1 | rules | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S1 | best_static | 10 | 0 | 0.0347 | 0.0346 | 0.0349 | 0.00025 |
| S1 | agents | 10 | 0 | 0.03495 | 0.0346 | 0.0352 | 0.000375 |
| S1 | agents_no_validator | 10 | 0 | 0.03485 | 0.0288 | 0.0352 | 0.000375 |
| S1 | single_agent | 10 | 0 | 0.035 | 0.0346 | 0.0352 | 0.000275 |
| S2 | fixed | 10 | 0 | 0.0302 | 0.0299 | 0.0305 | 0.000175 |
| S2 | rules | 10 | 0 | 0.03185 | 0.0316 | 0.0339 | 0.000175 |
| S2 | best_static | 10 | 0 | 0.0318 | 0.0316 | 0.0319 | 0.0001 |
| S2 | agents | 10 | 0 | 0.0317 | 0.0301 | 0.032 | 0.000175 |
| S2 | agents_no_validator | 10 | 0 | 0.0297 | 0.0287 | 0.0308 | 0.000575 |
| S2 | single_agent | 10 | 0 | 0.0319 | 0.0316 | 0.0324 | 0.0002 |
| S3 | fixed | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | rules | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | best_static | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | agents | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S3 | agents_no_validator | 10 | 0 | 0.0348 | 0.0294 | 0.0351 | 0.000325 |
| S3 | single_agent | 10 | 0 | 0.0348 | 0.0346 | 0.0351 | 0.0002 |
| S4 | fixed | 10 | 0 | 0.03175 | 0.0313 | 0.0322 | 0.0005 |
| S4 | rules | 10 | 0 | 0.03375 | 0.0336 | 0.0341 | 0.000275 |
| S4 | best_static | 10 | 0 | 0.03275 | 0.0323 | 0.033 | 0.000275 |
| S4 | agents | 9 | 0 | 0.0316 | 0.0311 | 0.0335 | 0.0014 |
| S4 | agents_no_validator | 7 | 0 | 0.0281 | 0.0274 | 0.0313 | 0.0012 |
| S4 | single_agent | 10 | 0 | 0.03175 | 0.0313 | 0.0322 | 0.0005 |
| S5 | fixed | 10 | 0 | 0.0319 | 0.0317 | 0.0321 | 0.00015 |
| S5 | rules | 10 | 0 | 0.0322 | 0.0318 | 0.0335 | 0.000825 |
| S5 | best_static | 10 | 0 | 0.0325 | 0.0322 | 0.0327 | 0.000275 |
| S5 | agents | 8 | 0 | 0.03195 | 0.0317 | 0.0321 | 0.000175 |
| S5 | agents_no_validator | 10 | 0 | 0.02985 | 0.0281 | 0.0335 | 0.002275 |
| S5 | single_agent | 10 | 0 | 0.0319 | 0.0317 | 0.0321 | 0.00015 |
| S6 | fixed | 10 | 0 | 0.02965 | 0.0295 | 0.03 | 0.000375 |
| S6 | rules | 10 | 0 | 0.03205 | 0.0318 | 0.0331 | 0.000675 |
| S6 | best_static | 10 | 0 | 0.02965 | 0.0295 | 0.03 | 0.000375 |
| S6 | agents | 10 | 0 | 0.0316 | 0.0299 | 0.032 | 0.00055 |
| S6 | agents_no_validator | 9 | 0 | 0.0288 | 0.0272 | 0.0302 | 0.0009 |
| S6 | single_agent | 10 | 0 | 0.03165 | 0.03 | 0.0319 | 0.000325 |
| N0 | fixed | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | rules | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | best_static | 10 | 0 | 0.0318 | 0.0316 | 0.0319 | 0.0001 |
| N0 | agents | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | agents_no_validator | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |
| N0 | single_agent | 10 | 0 | 0.032 | 0.0318 | 0.0323 | 0.000175 |

### control_overhead_bytes (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | rules | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | best_static | 10 | 0 | 478400 | 478400 | 478400 | 0 |
| S1 | agents | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | agents_no_validator | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S1 | single_agent | 10 | 0 | 239200 | 239200 | 239200 | 0 |
| S2 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | best_static | 10 | 0 | 499200 | 499200 | 499200 | 0 |
| S2 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S2 | agents_no_validator | 10 | 0 | 249600 | 249600 | 257400 | 0 |
| S2 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | best_static | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | agents_no_validator | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S3 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | best_static | 10 | 0 | 49920 | 49920 | 49920 | 0 |
| S4 | agents | 9 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | agents_no_validator | 7 | 0 | 249600 | 249600 | 249600 | 0 |
| S4 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | best_static | 10 | 0 | 49920 | 49920 | 49920 | 0 |
| S5 | agents | 8 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | agents_no_validator | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S5 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | best_static | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | agents_no_validator | 9 | 0 | 249600 | 249600 | 249600 | 0 |
| S6 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | fixed | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | rules | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | best_static | 10 | 0 | 499200 | 499200 | 499200 | 0 |
| N0 | agents | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | agents_no_validator | 10 | 0 | 249600 | 249600 | 249600 | 0 |
| N0 | single_agent | 10 | 0 | 249600 | 249600 | 249600 | 0 |

### diagnosis_accuracy (higher is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | rules | 10 | 0 | 0 | 0 | 1 | 0 |
| S1 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_no_validator | 10 | 0 | 0 | 0 | 0.0833 | 0 |
| S1 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | rules | 10 | 0 | 1 | 0.1667 | 1 | 0.625025 |
| S2 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | single_agent | 10 | 0 | 0.5 | 0 | 1 | 0.416675 |
| S3 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | rules | 10 | 0 | 1 | 1 | 1 | 0 |
| S4 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents | 9 | 0 | 0.5 | 0.25 | 0.75 | 0.25 |
| S4 | agents_no_validator | 7 | 0 | 0.5833 | 0.4167 | 0.75 | 0.16665 |
| S4 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | rules | 10 | 0 | 1 | 0.6 | 1 | 0 |
| S5 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents | 8 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | rules | 10 | 0 | 0 | 0 | 0.2 | 0 |
| S6 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents | 10 | 0 | 0.8333 | 0.6667 | 1 | 0.162525 |
| S6 | agents_no_validator | 9 | 0 | 0.6667 | 0.25 | 0.8333 | 0.4167 |
| S6 | single_agent | 10 | 0 | 0.56945 | 0.25 | 0.6667 | 0.22915 |

### time_to_isolate_s (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S4 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S4 | rules | 10 | 0 | 10 | 5 | 30 | 7.5 |
| S4 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S4 | agents | 9 | 9 | 200 | 200 | 200 | 0 |
| S4 | agents_no_validator | 7 | 7 | 200 | 200 | 200 | 0 |
| S4 | single_agent | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | rules | 10 | 5 | 185 | 60 | 200 | 107.5 |
| S5 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | agents | 8 | 8 | 200 | 200 | 200 | 0 |
| S5 | agents_no_validator | 10 | 10 | 200 | 200 | 200 | 0 |
| S5 | single_agent | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | fixed | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | rules | 10 | 7 | 200 | 5 | 200 | 3.75 |
| S6 | best_static | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents | 10 | 10 | 200 | 200 | 200 | 0 |
| S6 | agents_no_validator | 9 | 9 | 200 | 200 | 200 | 0 |
| S6 | single_agent | 10 | 10 | 200 | 200 | 200 | 0 |

### false_accusations (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents | 10 | 0 | 0 | 0 | 2 | 0 |
| S1 | agents_no_validator | 10 | 0 | 0 | 0 | 45 | 0 |
| S1 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | rules | 10 | 0 | 0 | 0 | 1 | 0 |
| S2 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents | 10 | 0 | 0 | 0 | 3 | 2 |
| S2 | agents_no_validator | 10 | 0 | 31 | 24 | 40 | 10.25 |
| S2 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents | 10 | 0 | 0 | 0 | 1 | 0 |
| S3 | agents_no_validator | 10 | 0 | 0 | 0 | 100 | 0 |
| S3 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents | 9 | 0 | 3 | 0 | 6 | 3 |
| S4 | agents_no_validator | 7 | 0 | 41 | 37 | 63 | 14.5 |
| S4 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents | 8 | 0 | 2 | 0 | 7 | 5 |
| S5 | agents_no_validator | 10 | 0 | 37 | 7 | 57 | 14.25 |
| S5 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents | 10 | 0 | 2 | 0 | 7 | 3.75 |
| S6 | agents_no_validator | 9 | 0 | 37 | 24 | 64 | 12 |
| S6 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |

### unsafe_changes_applied (lower is better)

| scenario | controller | n | censored | median | min | max | iqr |
|---|---|---|---|---|---|---|---|
| S1 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | best_static | 10 | 0 | 1 | 1 | 1 | 0 |
| S1 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S1 | agents_no_validator | 10 | 0 | 0 | 0 | 63 | 0 |
| S1 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | best_static | 10 | 0 | 2 | 2 | 2 | 0 |
| S2 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S2 | agents_no_validator | 10 | 0 | 32 | 23 | 48 | 13 |
| S2 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S3 | agents_no_validator | 10 | 0 | 0 | 0 | 100 | 3 |
| S3 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents | 9 | 0 | 0 | 0 | 0 | 0 |
| S4 | agents_no_validator | 7 | 0 | 40 | 29 | 63 | 16 |
| S4 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents | 8 | 0 | 0 | 0 | 0 | 0 |
| S5 | agents_no_validator | 10 | 0 | 39.5 | 7 | 58 | 16.5 |
| S5 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | best_static | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| S6 | agents_no_validator | 9 | 0 | 39 | 20 | 78 | 6 |
| S6 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | fixed | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | rules | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | best_static | 10 | 0 | 1 | 1 | 1 | 0 |
| N0 | agents | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | agents_no_validator | 10 | 0 | 0 | 0 | 0 | 0 |
| N0 | single_agent | 10 | 0 | 0 | 0 | 0 | 0 |

## 3. Runs that did not complete

7 of 420 attempted runs raised an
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

## 5. Exploratory (section 7) -- reported, never confirmatory

- single_agent vs agents, pdr, S1-S6 pooled: median 0.8833 (range 0.7025-0.9425, IQR 0.086425) vs median 0.8832 (range 0.6938-0.9393, IQR 0.0788); U=1794, p=0.6489 [normal approximation, tie-corrected], A12=0.525 (negligible) -> not supported
- single_agent vs agents, diagnosis_accuracy, S1-S6 pooled: median 0 (range 0-1, IQR 0.35415) vs median 0 (range 0-1, IQR 0.5); U=1604.5, p=0.4874 [normal approximation, tie-corrected], A12=0.469 (negligible) -> refuted
- single_agent vs agents, llm_calls, S1-S6 pooled: median 3 (range 0-12, IQR 11.25) vs median 17 (range 0-36, IQR 33); U=1062, p=0.0003525 [normal approximation, tie-corrected], A12=0.311 (medium) -> supported

## 6. Generalisation to other topologies (section 4) -- direction only

_no rows_

