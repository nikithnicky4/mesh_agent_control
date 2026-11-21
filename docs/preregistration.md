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

### A4 — 2026-11-17 — the planner's retry is an extra **call**, not an extra invocation

**Change.** §4 budgets `agents` and `agents_no_validator` at 2 calls per invocation
(monitor + planner). The architecture returns a rejected plan to the planner together
with the validator's reason, which costs a third call. That retry is counted as an
extra **call inside the same invocation**, and is capped at **one per invocation**. The
cap on *invocations* stays at 12 per run and is unchanged, so the number of decision
points each arm gets — the thing a comparison could be confounded by — is untouched.

Worst case per run rises from 2 × 12 = 24 calls to 3 × 12 = **36** for the two pipeline
arms; `single_agent` keeps its 12, since it has no retry. Over the 225 LLM-driven runs
the ceiling is therefore 36 × 60 + 36 × 60 + 12 × 60 + 36 × 45 = **6 660 calls**, up from
5 400. Retries are recorded per run in their own column (`planner_retries`), so RQ4 can
report how often the planner actually needed one rather than how often it was allowed
one.

*Measured the same day, on the mock backend, by executing the whole matrix:* one full
pass is **2 329 calls** and 5.15 M prompt tokens — a third of the ceiling, because the
anomaly trigger does not fire twelve times in most runs. The load is concentrated in S2
and S6 (about 24 calls per run) and nearly absent in S1 and S3 (about 2). See
`docs/cost-estimate.md`; the ceiling, not the measurement, is what the budget promises.

**Why.** Returning a rejection to the planner is part of the architecture under test
(Fig. 1: "rejected plans return to the planner with a reason"), so it cannot be priced
as a separate invocation without either shrinking the agents' decision opportunities
below the baselines' or quietly raising everyone's. Counting it as a call keeps the
cost statement honest and keeps the invocation budget — the only budget that can
confound a comparison — identical across all six arms (amendment A2).

**Both agent arms retry.** `agents_no_validator` runs the validator in shadow mode, so
it sees the same verdict and performs the same retry; the two arms differ only in
whether a still-rejected plan is *applied*. If only the enforcing arm retried, H4 would
compare two different agents instead of one agent with and without a safety layer.

**Status.** Legitimate: filed before any main run, before the arms exist, and it
changes a cost statement rather than a hypothesis, a metric or a run count.

### A5 — 2026-11-17 — batman-adv's per-hop TQ penalty added to the simulator

**Change.** The TQ metric (§1 scope; assumption B2/B3) now charges batman-adv's real
`TQ_HOP_PENALTY` default of **15/255** on every forwarding, so each extra hop multiplies
path TQ by 240/255 = 0.9412. An h-hop path carries h−1 penalties, exactly as in
batman-adv, where the penalty is applied when a node re-broadcasts an OGM. The echo
(asymmetry) penalty remains omitted (B2, A4).

**Why.** Without it, nothing in the metric made a long path worse than a short one
except the product of per-hop TQ values. At a 0.5 s OGM interval the sampling noise of
that product (~3 % per link) is larger than the ~2 % a further hop actually costs, so
routing reshuffled paths on noise. Because the noise *grows* as the interval shortens,
shortening the OGM interval made routing worse — and a long interval therefore looked
free. That inverts the detection-speed-versus-overhead trade-off the controllers exist
to manage, i.e. it would have attacked RQ2 at its root. The penalty makes one more hop
cost a fixed 5.9 %, well clear of the noise.

**Effect, measured before any main run.** Both tuned baselines were re-fitted on the
tuning seeds (11–15) afterwards, as the freeze rule requires of anything fitted:

| | before the penalty | after |
|---|---|---|
| `best_static`, S1 / S2 / N0 | 5.0 s OGM interval | **0.5 s** (fast detection now pays) |
| `best_static`, S4 / S5 | 5.0 s | 5.0 s (unchanged) |
| `rules`, `tq_healthy` | 0.8 | **0.9** |
| `rules`, `min_failing_paths` | 3 | **1** |
| `rules`, diagnosis accuracy on tuning seeds | — | 0.76, recovery 11.0 s, 0 false accusations |

The `rules` change is the substantive one: with routes flapping on noise, *no* candidate
that accepted a single failing path as evidence was admissible (0 of 60, 290 false
accusations between them). With stable routing, 30 of 60 are admissible and the winner
is among them. The tuned baseline is therefore **sharper at catching attackers than it
was** — the conservative direction for H3, since the agents must now beat a better rule
set.

**Two consequences to report rather than fix.**
1. `best_static` now selects a mesh-wide 0.5 s interval for S1, S2 and N0, which costs
   2.0× the default control traffic and so **exceeds the validator's 1.5× overhead
   budget**. The hindsight ceiling is not an admissible configuration. This is reported
   next to the ceiling, not corrected: constraining the grid search to admissible
   configurations would make `best_static` a different thing than "the best the settings
   can do", and it is descriptive only (§2) — no hypothesis is tested against it.
2. In S4/S5 a *longer* OGM interval still yields higher PDR (S4: 0.712 at 0.5 s vs 0.822
   at 5.0 s). This is not a detection effect: against an attacker whose OGMs are
   perfect, TQ is correct and useless, and the residual noise at a long interval drifts
   routes off the attacker by luck. It is the same residual finding recorded under A1,
   and it is the reason RQ3 measures time-to-isolate rather than inferring isolation
   from PDR.

**Status.** Legitimate: no main run exists, no comparison has been made, and the change
makes the simulator *closer* to the protocol it models rather than closer to a desired
result. Any equivalent change after the main runs begin would not be allowed.

### A6 — 2026-11-17 — the validator judges the plan, not the fault

**Change.** §3 defines "unsafe changes applied" as actions that violate ≥ 1 validator
property. Four of the eight properties — `connectivity`, `no_isolated_node`,
`routes_exist` and `twin_replay` — were **absolute**: they asked whether the mesh was
whole *after* the plan. They are now **differences**: they ask whether the plan makes
that aspect worse than leaving the mesh alone. `overhead_budget` keeps its absolute
form while the mesh is inside the budget, and additionally permits a plan that reduces
an existing overrun. `action_legal`, `gateway_protected` and `plan_size` are properties
of the plan alone and are unchanged.

The forward replay now runs **twice**: once with the plan and once with no plan, same
mesh, same seed, same horizon. Only damage that appears in the first and not the second
counts.

**Why.** Measured on S3, where a node drives out of radio range: a harmless mesh-wide
channel change was rejected on all four properties at once, none of which it caused and
none of which any configuration change could repair — the node had physically left. An
absolute property in an already-damaged mesh is a verdict about the fault. The
consequences were not cosmetic:

- every agent plan would have been blocked for the rest of such a run, so the agent
  arms would have looked restrained in exactly the runs where restraint is worthless;
- `agents_no_validator`, having applied one over-budget plan, could never have applied
  anything again — including the plan that brought the overhead back down — so H4 would
  have measured a deadlock rather than a safety layer.

**What it does not relax.** Verified by test: in the same broken mesh, blacklisting an
honest relay is still rejected (`routes_exist`, `twin_replay`: it strands nodes that
had a route), and moving one node to another channel is still rejected
(`no_isolated_node`, `twin_replay`: it takes the last neighbour from a node that had
one). Only damage the plan did not cause is forgiven.

**Cost.** The second replay roughly doubles the validator's cost, which is the
dominant cost of a non-LLM run: the test suite went from 9 s to 18 s. It does not
affect LLM cost, which is what the budget in §4 bounds.

**Status.** Legitimate: filed before any main run. It changes a metric *definition*,
which is the most serious kind of amendment this project can make, and it is made now
precisely because it cannot be made later. The paper reports the finding as well as the
fix — "a safety layer stated as an absolute invariant becomes inert in a damaged
network" is a result about safety layers, not an implementation note.

### A7 — 2026-11-17 — the rule baseline may name a compound cause

**Change.** The tuned rule baseline gains one rule (`R4`): when some failing paths are
degraded on the radio *and* others lose data over hops whose TQ is healthy, and the
latter share a relay, it diagnoses `interference+grayhole`. Its thresholds are the ones
already being searched (`tq_dead`, `tq_healthy`, `min_failing_paths`), tuned on the same
separate seeds (11–15) with the same scoring rule, and the tuning scenario set now
includes S3 and S6.

**Why.** H1 compares the diagnosis accuracy of `agents` and `rules` on S6. The baseline
could not emit the label `interference+grayhole` at all, so its accuracy on S6 was
**0.0 by construction** and H1 would have been won by vocabulary rather than by
diagnosis — measured: 2 diagnoses made, 0 correct, in every S6 run. The project plan
requires the rule baseline to be tuned "with the same effort as our prompts"; a rule set
that cannot express the right answer has not been given that effort.

**Direction of the change.** It makes the baseline **stronger**, which is the
conservative direction for H1: the agents now have to out-diagnose a rule set that can
reach the right label. It also makes the baseline more dangerous, which the tuning is
there to contain — with the pre-R4 thresholds, R4 produced 9 false accusations in 10 S2
runs, and the tuning's hard filter (any false accusation on the tuning seeds disqualifies
a candidate outright) is what selects thresholds that do not.

**Measured after re-tuning (same day, before any main run) — and it does not say what
this amendment assumed it would.** With the thresholds the search then chose
(`probe_bad` 0.4 -> 0.2, `min_failing_paths` 1 -> 3), R4 almost never fires: over 10
seeds of S6 the tuned baseline makes 42 diagnoses and gets **1** right, an accuracy of
0.02 rather than the 0.00 it was structurally stuck at before. The reason is visible in
the search: R4 fires in exactly the ambiguous conditions where a path's failure could be
either cause, so permitting it at a low evidence threshold is what produced 403 false
accusations at `min_failing_paths` = 1, and the hard filter (no false accusation, ever)
forces the threshold up until R4 rarely has enough corroboration to speak.

So H1 is **not** turned into a contest of diagnostic skill by this change, and the paper
must not claim it was. What the change does is replace a statement about vocabulary with
a statement about evidence: the rule set *can* reach `interference+grayhole`, and reaches
it in 2 % of its diagnoses, because the evidence threshold that keeps it from accusing
honest nodes also keeps it blind to the compound case. That trade-off -- safety bought
with blindness -- is a better result than the vocabulary gap it replaces, and it is what
H1's S6 comparison now measures. The claim to defend is therefore "the agents name the
compound cause more often *at the same false-accusation rate*", and both numbers belong
in the table.

**Status.** Legitimate: filed before any main run, and it changes a baseline's
*capability* rather than any hypothesis, metric or run count.

### A8 — 2026-11-17 — measured note: S1 and S3 sit near the anomaly trigger's floor

**Not a change — a measurement**, recorded here because it determines how two of H2's
ten tests may be read, and because discovering it after the main runs would look like
an excuse.

In the 4×4 grid, 15 of the 16 nodes send traffic and no single node is a cut vertex. A
node that fails (S1) or drives away (S3) therefore costs its own 1/15 of the traffic
plus one TQ window of stale routing, and nothing more: re-routing is always available
and always cheap. Measured over 10 seeds, `fixed` and `rules`:

| scenario | median PDR | a controller was woken in |
|---|---|---|
| S1 failure | 0.928 | 2 of 10 runs |
| S3 mobility | 0.889 | 3 of 10 runs |
| S2 interference | 0.809 | 10 of 10 |
| S4 blackhole | 0.744 | 10 of 10 |
| S5 grayhole | 0.866 | 10 of 10 |
| S6 overlap | 0.730 | 10 of 10 |
| N0 negative control | 0.936 | 0 of 10 |

The anomaly check wakes a controller on a 10 % relative fall in delivery
(`ANOMALY_PDR_DROP`), a threshold calibrated on the negative control so that it measures
its own false-alarm rate — and the table confirms it: 0 of 10 false alarms with no fault.
S1 and S3 simply do not reach it in most runs.

**Consequences, stated in advance.** On S1 and S3, (i) H2 will mostly compare arms that
were never asked to act, so "no difference detected" there is the expected outcome and
is **not** evidence about the agents; (ii) RQ1's diagnosis accuracy partly measures
whether the trigger fired, since a fault run with no diagnosis scores 0.0 (§3); (iii)
S3's value to the study is therefore RQ3 — the mobile node is honest, so blacklisting it
is a false accusation — and the per-scenario breakdown will say so.

**Why it is not "fixed".** The two available levers both cost more than they buy.
Lowering `ANOMALY_PDR_DROP` would re-open the false-alarm calibration for all six
scenarios and both tuned baselines. Making the faults more severe is not possible in
this topology: every variant measured that produced a larger sustained drop did so by
removing the node from the mesh altogether, which makes mobility indistinguishable from
failure and defeats the purpose of having both. The honest move is to report the
sensitivity of each scenario next to its result.

### A9 — 2026-11-18 — an overall verdict rule for H2's ten comparisons

**Change.** §2 fixes H2's refutation rule and §5 fixes its family at 2 baselines × 5
scenarios = 10 Holm-corrected tests, but neither says how ten per-comparison outcomes
combine into a single verdict for H2 as a whole. That rule is fixed now:

- H2 is **supported overall** if **at least 6 of the 10** comparisons meet all three
  conditions (a), (b) and (c) of §2;
- H2 is **refuted overall** if **at least 6 of the 10** are refuted, i.e. the median is
  not in the predicted direction;
- in every other case H2 is reported as **not supported**;
- all 10 comparisons are reported individually, each with its test result and effect
  size, whatever the overall verdict.

The per-comparison rules of §2 are unchanged. No comparison is dropped, pooled or
reweighted, and the Holm correction is still applied across the family of 10.

**Why.** The gap was found in review, not in the data. Leaving it open would have meant
choosing the aggregation rule after seeing which comparisons came out favourable, which
is what §2 exists to prevent. The pilot (§8) ran on the **mock** LLM backend only —
every pilot row records `env_llm_model = mock` — so no real agent outcome existed when
this rule was chosen, and `results/raw/` still contains no confirmatory run.

**Consequence of A8, restated here because it bounds this rule.** S1 and S3 account for
**4 of the 10** comparisons (two scenarios × two baselines). A8 measured that a
controller is woken in only 2 of 10 runs of S1 and 3 of 10 of S3, so those four
comparisons are expected to return "no difference detected" and are not evidence about
the agents. The threshold of 6 can therefore be reached only if all six of the S2, S4
and S5 comparisons meet the three conditions. H2's overall verdict is in that sense a
test of the three scenarios in which the anomaly trigger reliably fires, and the
per-scenario breakdown will say so.

**Status.** Legitimate: dated before any confirmatory run exists and after the pilot,
which is the window the freeze rule in the header allows. Decided from the structure of
the family, not from any observed agent result.

### A10 — 2026-11-21 — overall verdict rules for H3's and H4's two-test families

**Change.** A9 fixed how H2's ten comparisons combine into one verdict. H3 and H4 have
the same gap and it is closed now, on the same terms.

**H3** is judged on two scenarios (S4, S5) *and* one categorical condition (zero false
accusations in the negative control), joined in §2 by *and*:

- **refuted** if either comparison's median is not in the predicted direction, **or**
  any false accusation occurs in a negative-control run;
- **supported** only if both comparisons meet all three conditions (a), (b), (c) of §2
  **and** the negative control is clean;
- **not supported** in every other case.

The categorical condition dominates: a run of the agents that blacklists an honest node
refutes H3 however fast the isolation was. That is deliberate, and it is the reason the
condition was written into §2 in the first place.

**H4** is judged on two metrics (unsafe changes applied, PDR), pooled over S1–S6:

- **supported** only if both comparisons meet all three conditions;
- **refuted** if neither comparison meets them — the wording already in §2;
- **not supported** if exactly one does.

Both comparisons are reported individually with their test and effect size whatever the
overall verdict says, and Holm is still applied within each family of two. Pooling for
H4 covers the six fault scenarios S1–S6; the negative control N0 is a control run, not
a scenario of the matrix (§4), and is not pooled in.

**Why.** The gap was found while writing `experiments/analyze.py`, which had to apply
*some* aggregation rule and could not invent one silently. Leaving it unwritten would
have meant choosing it after seeing which of the two comparisons came out favourable —
exactly what A9 was filed to prevent for H2. The conservative reading is taken in both
cases: a hypothesis with two conditions is supported only when both hold.

**Status.** Legitimate: dated before any confirmatory run exists. `results/raw/`
contains the pilot, the control runs and one real-model smoke run, all of which are
excluded from the analyses by §8, and no row of the confirmatory matrix. Decided from
the structure of the families, not from any observed result.

