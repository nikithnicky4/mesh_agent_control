# Preregistration — **FROZEN 2026-11-12**

This document fixes the hypotheses, metrics, run counts and statistics **before any main
run exists**. At the time of freezing, `results/raw/` contains only the Day-1 node-failure
demo (no controller, no LLM, no comparison), so none of the decisions below could have been
influenced by a result.

**Freeze rule.** The commit that adds this file is the freeze point. Anything changed later
must be added to §9 as a dated amendment with a reason, never by editing the text above it.
Design changes are allowed **after the pilot** (§8) and **never after the main runs begin**.

---

## 1. Scope of the claim

A simulated batman-adv-like mesh (see `docs/assumptions.md`), not real hardware. Claims are
about the *control loop* — diagnose, plan, validate, apply — not about PHY/MAC behaviour or
about batman-adv's exact TQ arithmetic. Results generalise to other mesh routing protocols
only insofar as they share the property exploited here: a routing metric computed from
control-plane messages, which cannot observe data-plane forwarding.

## 2. Hypotheses and refutation rules

Each hypothesis is directional and is judged by three conditions **together**:
(a) the median is in the predicted direction, (b) the Holm-adjusted two-sided
Mann–Whitney U p-value is < 0.05, (c) the Vargha–Delaney effect size is at least *small*
(A12 ≥ 0.56 or ≤ 0.44). If (a) fails, the hypothesis is **refuted**. If (a) holds but (b) or
(c) fails, it is reported as **not supported** — never as a weaker positive claim.

| ID | RQ | Comparison | Metric | Predicted direction | Refuted if |
|---|---|---|---|---|---|
| **H1** | RQ1 | `agents` vs `rules`, scenario **S6** (interference + grayhole at once) | per-run diagnosis accuracy | agents **higher** | median diagnosis accuracy of `agents` is not higher than that of `rules` |
| **H2** | RQ2 | `agents` vs `fixed`, and `agents` vs `rules`, scenarios **S1–S5** | recovery time (s) | agents **lower** | median recovery time of `agents` is not lower than both baselines |
| **H3** | RQ3 | `agents` vs `rules`, scenarios **S4, S5** | time to isolate the attacker (s) | agents **lower**, *and* zero false accusations in the negative control | median time to isolate is not lower, **or** any false accusation occurs in a negative-control run |
| **H4** | RQ4 | `agents` vs `agents_no_validator`, all scenarios pooled | (i) unsafe changes applied per run, (ii) PDR | removing the validator **increases** unsafe changes **and lowers** PDR | neither metric differs (both fail conditions b/c) |

`best_static` is a hindsight upper bound and is **not** part of any hypothesis test; it is
reported descriptively as the ceiling. `single_agent` is an exploratory ablation (§8).

## 3. Operational metric definitions

Fixed now so that no definition can be chosen after seeing the data.

| Metric | Definition |
|---|---|
| **PDR** | delivered data packets / sent data packets in one run, warm-up (first 10 s) excluded. A packet a down node never sent is not counted as lost. |
| **Pre-fault PDR** | PDR over `[warmup, fault_time)`, i.e. `[10 s, 100 s)`. |
| **Recovery time** | time from `fault_time` until PDR reaches **0.95 × pre-fault PDR** and *stays there for 2 consecutive 5 s buckets* (= 10 s, one TQ window); the reported value is the start of the first of those buckets. See amendment A1. **Censoring rule:** a run that never reaches it is recorded as the maximum possible value, `run_end − fault_time = 200 s`, and counted separately as censored. Censored runs are all tied at the maximum, so rank-based tests remain valid; the censored count is always reported next to the median. **Noise floor:** the negative control (no fault at all) yields recovery times of 5–10 s, so any recovery time in that band must be read as "no measurable degradation", not as a fast repair. |
| **Diagnosis accuracy** | per run: number of agent diagnoses whose `cause` equals the scenario's ground-truth label / number of diagnoses made. A run in which a fault was injected but no diagnosis was ever produced scores **0.0** (failing to diagnose is not neutral). |
| **Time to isolate** | time from `fault_time` until an *applied* action blacklists the true attacker. Censored at 200 s, as above. |
| **False accusation** | count per run of *applied* blacklist actions naming an honest node. |
| **Unsafe changes applied** | count per run of applied actions that violate ≥ 1 validator property (connectivity, no isolated node, overhead budget, ≤ N changes per round, or twin replay). The validator runs in **shadow mode** for every controller: it always evaluates and records a verdict, and only blocks when the controller is `agents`. Without this, H4 cannot be measured. |
| **Control overhead** | total OGM bytes transmitted in a run (`ogm_transmissions × 52 B`). |
| **LLM cost** | calls per run, prompt + completion tokens per run, wall-clock decision latency per invocation. Simulated time is paused while agents think (D1), so latency never affects PDR. |

Ground-truth cause label per scenario: `failure` (S1), `interference` (S2), `mobility` (S3),
`blackhole` (S4), `grayhole` (S5), `interference+grayhole` (S6).

## 4. Number of runs

A run is one `(topology, scenario, controller, seed)`. Run length 300 s, fault injected at
t = 100 s, warm-up 10 s. Seeds are the fixed list **1–10** (primary) and **1–5**
(secondary), reused across controllers so that every controller meets the same fault
realisations. Run order is **randomised** with a recorded order seed, and the runner is
resumable (a run whose CSV exists is skipped).

**Primary (confirmatory — the only runs H1–H4 are judged on):**
16-node 4×4 grid × scenarios S1–S6 × controllers {fixed, rules, best_static, agents,
agents_no_validator, single_agent} × 10 seeds = **360 runs**, of which 180 are LLM-driven.

**Secondary (generalisation; reported, never used to refute):**
topologies {9-node 3×3 grid, 25-node 5×5 grid, 16-node random (fixed layout seed)} ×
scenarios {S1, S4, S6} × controllers {fixed, rules, agents} × 5 seeds = **135 runs**,
45 of them LLM-driven.

**LLM budget.** Agent invocation is event-triggered and capped at **12 invocations per run**
(pre-specified). `agents` and `agents_no_validator` use 2 calls per invocation (monitor +
planner); `single_agent` uses 1. Worst case ≈ 24 calls/run × 225 LLM runs ≈ **5 400 calls**.
A ~400/day hosted free tier cannot carry this, so the frozen model is a **local Ollama
model** (unlimited, reproducible); hosted providers are used only for a smoke test and for
a model-sensitivity check reported as exploratory. One model id, fixed before the main runs
and recorded in every CSV row.

Power: with n = 10 vs 10 the smallest attainable two-sided Mann–Whitney U p-value is
≈ 1.1 × 10⁻⁵, so even the strictest Holm-adjusted threshold in the largest family
(0.05/10 = 0.005) is attainable. n = 10 is therefore sufficient *in principle*; the pilot
(§8) checks whether the observed spread makes it sufficient *in practice*, and raising the
seed count is permitted at that point and at no later point.

## 5. Statistical analysis

- **Descriptives:** median, range (min–max) and IQR for every metric and cell. Means are
  not reported as the headline, because recovery time is censored and skewed.
- **Test:** two-sided **Mann–Whitney U** per comparison (non-parametric; no normality
  assumption, and robust to the ties that censoring creates). The same seeds are used across
  controllers, so a paired test would have more power — the unpaired test is kept because it
  is the prescribed one and is the conservative choice.
- **Effect size:** **Vargha–Delaney A12**, reported for every test. Thresholds: 0.56 small,
  0.64 medium, 0.71 large (and symmetrically 0.44/0.36/0.29 in the other direction).
- **alpha = 0.05**, two-sided.
- **Multiple comparisons:** **Holm** correction applied *within each hypothesis family*:
  H1 = 1 test; H2 = 2 baselines × 5 scenarios = 10 tests; H3 = 2 tests; H4 = 2 tests.
  Families are not pooled across hypotheses, and this split is fixed now.
- **Reporting rule:** no comparison is ever described as "better", "faster" or "improved"
  without the test result **and** the effect size next to it. A median difference with
  p ≥ 0.05 is reported as "no difference detected".

## 6. Control runs — must pass **before** the main runs

If any control fails, the main runs do not start; the cause is fixed and the controls are
re-run. Control-run results are reported in the paper whether they pass or fail.

| Control | Setup | Pass criterion |
|---|---|---|
| **A/A** | `fixed` vs `fixed`, different seeds, no fault | no significant difference (p ≥ 0.05) on PDR. A "significant" A/A result means the pipeline or the seeding is broken. |
| **Positive** | blackhole dropping 100 % on the only path to the gateway | both `rules` and `agents` detect it via probes — proves the telemetry/detection pipeline can see what it must see |
| **Negative** | no fault injected at all | `agents` apply no harmful change, **zero** false accusations, PDR stays stable |
| **Perturbation** | other topology seeds and a different run order | the conclusions of H1–H4 are unchanged in direction |

## 7. What is *not* preregistered (exploratory)

Reported, but never used to confirm a hypothesis, and always labelled exploratory:
S7 prompt injection; `single_agent` vs `agents`; model-sensitivity across providers;
non-determinism at temperature 0; any metric or comparison not listed in §2–§3.

## 8. Pilot

Before the main runs: **2 scenarios × 3 seeds × shortened duration** with the mock LLM and
then with the frozen real model. The pilot checks that the pipeline runs end to end, that
the call budget holds, and that the observed spread is compatible with n = 10. The design
may be changed after the pilot — with the change recorded in §9 — and **not** afterwards.
Pilot runs are written to `results/raw/pilot/` and are excluded from all analyses.

## 9. Amendments

### A1 — 2026-11-12 — recovery must be *sustained* (same day as the freeze)

**Change.** §3: recovery time now requires PDR to hold at or above the target for **2
consecutive 5 s buckets**, instead of a single bucket. The reported time is the start of the
first of them. Implemented as `SUSTAINED_BUCKETS = 2` in `src/meshsim/metrics.py`.

**Why.** On the first 16-node scenario runs, S4 (blackhole) reported recovery at 15 s while
the attacker was still dropping every packet routed through it: one noisy 5 s bucket crossed
the threshold by chance. Routing alone can never recover from a blackhole, so a definition
that says it did is measuring noise, and H2 would have been scored on it.

**How the new value was chosen — not by looking at S4.** Candidate rules were calibrated on
the **negative control** (no fault injected), where recovery time should be ≈ 0 by
construction, so it measures the rule's own noise floor:

| rule | negative control (5 seeds) | verdict |
|---|---|---|
| 1 bucket (5 s held) | 0–5 s | too loose: S4 "recovers" during an ongoing attack |
| **2 buckets (10 s held)** | **5–10 s** | **chosen**: one TQ window, noise floor stays small |
| 4 buckets (20 s held) | 0–45 s | too strict: reports 45 s of "recovery" when nothing broke |

The 4-bucket rule would have suited S4 better, and was rejected anyway, because the negative
control shows it mistakes ordinary fluctuation for a 45 s outage.

**Status.** Legitimate under the freeze rule: no controller exists, no comparison has been
run, and no hypothesis could have been affected. Any further change to this definition after
the pilot would be an amendment of the same kind; after the main runs begin, none is allowed.

**Residual finding, to report rather than fix.** Even with the sustained rule, S4 under no
controller sometimes shows a recovery time (routes drift away from the attacker by chance)
and sometimes does not. This is a property of the attack, not of the metric: it is the reason
RQ3 measures *time to isolate the attacker* rather than inferring isolation from PDR.

### A2 — 2026-11-15 — the decision budget applies to **every** controller

**Change.** §4 caps *agent* invocations at 12 per run. The control loop now gives every
arm the same cap (`DECISION_BUDGET = 12` in `src/meshsim/parameters.py`): each
controller is asked at most 12 times per run, however cheap it is to ask.

**Why.** The cap exists to bound LLM cost. Left as written, it would also have bounded
only the LLM arms' *opportunities to act*: at a 5 s check interval a 300 s run offers
about 40 decision points, so `rules` would have had 40 chances to react and `agents`
12. A difference in recovery time would then partly measure the cap rather than the
method. Capping all arms equally removes that confound and can only disadvantage the
baselines, which is the conservative direction for H2 and H3.

**Status.** Legitimate: no main run exists, no comparison has been made, and the change
is a property of the shared loop rather than of any arm.

### A3 — 2026-11-15 — an abstention is not a wrong diagnosis

**Change.** §3 defines diagnosis accuracy as correct diagnoses / diagnoses made. A
decision now counts as a *diagnosis* only when the controller names a cause; a decision
whose cause is `unknown` (a controller inside its cooldown, or one with no diagnosis
step at all) counts as an **abstention** and enters neither numerator nor denominator.
The rule that a fault run with **no** diagnosis at all scores **0.0** is unchanged, so
silence is still not neutral. Abstentions are recorded per run in their own column.

**Why.** Without this, a controller that answers once correctly and then stays quiet
during its cooldown would score 1/4 while a controller that answers once correctly and
is never asked again would score 1/1 — the metric would be measuring how often each arm
happened to be polled. `fixed` still scores 0.0 on every fault run, because it never
names a cause and the no-diagnosis rule applies.

**Status.** Legitimate: decided before any main run, from the structure of the metric
and not from any observed result.
