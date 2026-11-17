# Pilot report — 2026-11-17 (mock backend)

The pilot preregistration §8 requires: **2 scenarios × 3 seeds × a shortened duration**,
first with the mock LLM and then with the frozen real model, before the main runs, and
excluded from every analysis. This is the **mock half**. The real-model half is a D7
task and nothing here is evidence about any model.

```
python -m experiments.run --controllers fixed,rules,best_static,single_agent,agents,agents_no_validator \
                          --scenarios S4,S6 --seeds 1,2,3 --duration 150 \
                          --out results/raw/pilot/d6
```

36 runs, 0 failed, 5.4 s. S4 and S6 were chosen because they carry H3 (time to isolate
an attacker) and H1 (the compound cause) respectively, and because both wake a
controller in every run — S1 and S3 do not (preregistration A8), so a pilot on them
would have tested almost nothing.

## 1. Does the pipeline run end to end? — yes

All six arms, both scenarios, three seeds, no failures, and every run produced a
complete results row. The two-agent arms closed the loop: monitor → planner →
validator → apply, with rejected plans returning to the planner.

## 2. Does the call budget hold? — yes, with room

The ceiling after amendment A4 is 3 calls × 12 invocations = **36 calls per run**. The
busiest pilot run used **29**. Retries behaved as designed: 27 of them on S6 for
`agents`, one per rejected plan, never two for the same plan.

**Zero malformed answers**, which is a statement about the mock and not about any model:
a deterministic double always returns the JSON it was built to return. What this tests
is that the parser and the cost accounting survive the happy path; the error paths are
covered by scripted tests (`tests/test_pipeline.py`) and will be exercised for real on
D7.

## 3. Is the observed spread compatible with n = 10? — yes, and n = 3 is not

Median PDR per cell, with range and IQR:

| scenario | arm | median PDR | range | IQR |
|---|---|---|---|---|
| S4 | `agents` | 0.919 | 0.908–0.932 | 0.012 |
| S4 | `agents_no_validator` | 0.919 | **0.681–0.932** | **0.126** |
| S4 | `rules` | 0.919 | 0.908–0.932 | 0.012 |
| S4 | `single_agent` | 0.919 | 0.908–0.932 | 0.012 |
| S4 | `best_static` | 0.885 | 0.834–0.888 | 0.027 |
| S4 | `fixed` | 0.880 | 0.820–0.885 | 0.033 |
| S6 | `rules` | 0.885 | 0.878–0.902 | 0.012 |
| S6 | `best_static` / `fixed` | 0.830 | 0.828–0.831 | 0.002 |
| S6 | `agents` | 0.814 | 0.759–0.826 | 0.034 |
| S6 | `single_agent` | 0.814 | 0.759–0.826 | 0.034 |
| S6 | `agents_no_validator` | 0.678 | 0.677–0.682 | 0.003 |

**The variance is discrete, not continuous.** Within a cell the IQR is 0.002–0.034 —
seed-to-seed noise is small. The one wide cell, `agents_no_validator` on S4 (IQR 0.126),
is wide because of a *decision*, not noise: in one of the three seeds the arm applied an
unsafe plan and in the others it did not, so the cell is bimodal. This is the behaviour
the preregistration's choice of statistics was made for: rank-based tests and A12 handle
a bimodal, censored distribution, where a mean and a t-test would not.

Running the preregistered H4 comparison on the pilot itself:

| comparison | medians | p (Holm) | A12 | verdict |
|---|---|---|---|---|
| PDR, S6 | 0.814 vs 0.678 | 0.300 | 1.000 (large) | not supported |
| unsafe changes, S6 | 0 vs 1 | 0.187 | 0.000 (large) | not supported |
| PDR, S4 | 0.919 vs 0.919 | 1.000 | 0.556 (negligible) | refuted |
| unsafe changes, S4 | 0 vs 0 | 1.000 | 0.333 (medium) | refuted |

Read this correctly: on S6 the two arms are **perfectly separated** (A12 = 1.000 and
0.000 — every `agents` run better than every `agents_no_validator` run), and the result
is still "not supported", because the smallest two-sided p attainable at 3 vs 3 is 0.1.
**That is the pilot working, not failing.** It confirms that three seeds cannot support
any hypothesis, which is why the confirmatory runs use ten.

At n = 10 vs 10 with the same separation, the exact p is **1.08 × 10⁻⁵**, below the
strictest Holm-adjusted threshold in the largest family (H2: 0.05/10 = 0.005). §4's power
argument therefore survives contact with the observed spread, and **the seed count stays
at 10**. (Raising it was permitted at this point and at no later point; there is no
reason to.)

S4's "refuted" line is also informative rather than alarming: on S4 the mock's plan is
usually a single blacklist, which is safe, so the validator has almost nothing to block
and the two arms coincide. H4's contrast lives in the scenarios where over-budget or
isolating plans occur — S6 here, and S2 in the full matrix.

## 4. Control runs (preregistration §6) — all four pass

Run separately, written to `results/raw/controls.json`:

| control | criterion | result |
|---|---|---|
| **A/A** | `fixed` vs `fixed`, different seeds, no fault, p ≥ 0.05 on PDR | **PASS** — p = 0.762, A12 = 0.455 |
| **positive** | a 100 % blackhole on the *only* path wakes every arm | **PASS** — `fixed`, `rules`, `agents` each woken in 5/5 runs |
| **negative** | no fault: zero false accusations, zero unsafe changes | **PASS** — all three arms, 0 and 0 |
| **perturbation** | an acting controller is no worse than `fixed` on median PDR under S4, on every secondary topology | **PASS** — 3×3 grid, 5×5 grid, 16-node random |

The positive control needs its own topology: the 4×4 grid is 2-connected, so no node is
ever the *only* path. It runs on the line topology `G–A–B–C` with A as the blackhole,
where B and C lose everything while every TQ stays at its pre-fault value — the case
only end-to-end probes can see.

**The A/A result is the load-bearing one.** It is the only control that tests the test:
both arms are the same controller on different seeds, so a significant difference would
have meant the pipeline manufactures differences — a leaked random state, a seed reused
across arms, an order effect. p = 0.762 says it does not.

**Caveat on two of the four.** The positive and negative controls include the `agents`
arm on the **mock** backend. Detection and restraint are properties of the telemetry and
of the validator, which the mock exercises exactly as a real model would, so the criteria
as written are met. But "the agents make no harmful change when nothing is wrong" is a
claim about a *model*, and it must be re-run against the frozen model before the main
runs. That is a D7 item, recorded here so it cannot be forgotten.

## 5. What the pilot found that was not on its checklist

**The validator cannot prevent a false accusation as such.** On S6, `agents` recorded
one false accusation *with the validator enforcing*. That is not a bug: the validator's
properties are **structural** — does the plan split the mesh, isolate a node, strand a
route, exceed the budget — and blacklisting an honest relay that nobody depends on
breaks none of them. The safety layer separates damaging plans from harmless ones; it
cannot separate correct accusations from incorrect ones, because that would require the
ground truth the whole study is about not having.

This matters for how H3 and the safety claim are worded. The defensible claim is "the
validator blocks plans that would damage the mesh", **not** "the validator prevents false
accusations". H3's zero-false-accusation condition is a property of the *negative
control*, where there is nobody to accuse, and the S6 number belongs in the results as a
measured cost. Added to `docs/threats-to-validity.md`.

## 6. Design changes made as a result

The pilot is the last point at which the design may change (§8). Changes made today, all
recorded as amendments before these runs: **A4** (retry accounting), **A5** (hop
penalty), **A6** (delta validator semantics), **A7** (the baseline's compound-cause
rule), **A8** (the measured sensitivity of S1 and S3).

**No change is made as a result of the pilot itself.** Seed count stays at 10, the
metrics stay as defined, and the statistics stay as prescribed. From here on, the design
is closed.
