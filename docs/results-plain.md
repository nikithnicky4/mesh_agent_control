# The results in plain English

One page per verdict, one page per figure. Short sentences, no shortcuts, and every
number comes from `results/analysis/`, which is generated from `results/raw/`.

Everything here is the **primary confirmatory batch**: a 16-node 4×4 grid, 7 scenarios
(S1–S6 plus the no-fault control N0), 6 controllers, 10 seeds each. 420 runs were
attempted and 413 produced a row. Every run used the same frozen local model,
`mesh-qwen3b:v1`, at temperature 0. The whole batch took 57.7 hours on this laptop.

**The honest one-sentence summary.** The agent team is good at *saying what is wrong* when
the picture is confusing, and bad at *fixing it* — and the one safety claim that held up
is that our deterministic validator really does stop the agents from damaging the mesh.

| | What we asked | Verdict |
|---|---|---|
| **H1** | Do the agents name the cause better than tuned rules when two faults overlap? | **Supported** |
| **H2** | Do the agents restore delivery faster than doing nothing and than tuned rules? | **Refuted** |
| **H3** | Do the agents find and isolate the attacker faster than tuned rules? | **Refuted** |
| **H4** | Does removing the validator cause unsafe changes and lower delivery? | **Supported** |

Two of four preregistered hypotheses were refuted. That is a result, not a failure of the
project. The headline of the paper follows the hypotheses that survived.

---

## Page 1 — H1: naming the cause. **Supported.**

**The question.** Scenario S6 switches on two problems at the same time: radio
interference in one area, *and* a grayhole — a node that forwards the routing messages
honestly but silently throws away a share of the real data. The symptoms overlap. Can the
agents name the cause more often than a tuned threshold rule?

**What we measured.** For each run: of all the diagnoses the controller produced, how many
named the ground-truth cause. A run with a fault but no diagnosis at all scores 0.

**What came out.**

| | median accuracy | runs |
|---|---|---|
| `agents` | **0.83** | 10 |
| `rules` | **0.00** | 10 |

The test: p = 0.000085 after correction, effect size A12 = 1.00. A12 = 1.00 means every
single agent run scored higher than every single rule run. There is no overlap at all.

**What it means.** This is the one thing the LLM clearly adds. The rules cannot say
"interference *and* grayhole", because a threshold rule fires on one condition at a time.
The agents read the whole picture — probes failing on one path while link quality stays
high elsewhere — and named the compound cause. This is RQ1 and it is the paper's strongest
positive finding.

**What it does not mean.** Naming the cause is not the same as fixing it. See H2 and H3.
And the accuracy comes at a price: on S6 the agents blacklisted honest nodes **26 times**
across 10 runs (median 2 per run). The rules did it zero times. Being right about *what*
is wrong did not stop the agents being wrong about *who*.

**If you are asked "isn't 0.00 for the rules suspicious?"** — no, and we checked. Amendment
A7 deliberately gave the rule baseline the ability to name a compound cause, so this is not
a strawman. Its threshold was pushed up by the no-false-accusation filter during tuning, so
the rule almost never fires on the compound case. That trade-off is stated in A7 and it is
the honest reason the number is 0.

---

## Page 2 — H2: restoring delivery. **Refuted.**

**The question.** After a fault, how long until packet delivery is back to 95 % of what it
was before, and *stays* there for two 5-second buckets? We compared the agents against
`fixed` (change nothing, ever) and against `rules`, in S1–S5. That is 10 comparisons.

**The rule we fixed in advance.** Amendment A9: H2 is supported overall if at least 6 of
the 10 comparisons come out in the agents' favour, refuted if at least 6 come out against.

**What came out.** 1 supported, 1 not supported, 8 refuted. So: **refuted**.

The one that worked, and it is a real result:

| S2 (interference) | median recovery |
|---|---|
| `agents` | **32.5 s** |
| `fixed` | **200 s — never recovered, in all 10 runs** |

p = 0.0075 after correction, A12 = 0.10, large. Against doing nothing, on the scenario
where a controller actually has something to do, the agents work.

The one that hurts:

| S4 (blackhole) | median recovery |
|---|---|
| `agents` | **180 s** |
| `rules` | **10 s** |

**What it means.** Against a baseline that never acts, the agents help. Against a *tuned
rule baseline*, they do not — in S2 the rules recovered in 12.5 s against the agents'
32.5 s, and in S4 the rules were 18× faster. The agents are slower because they spend
decision rounds on the wrong action: the diagnosis arrives, but the repair does not follow
from it.

**The caveat you must state.** 4 of the 10 comparisons are S1 and S3, and amendment A8
measured *before* these runs that S1 and S3 wake a controller in only 2–3 runs out of 10 —
the problem is too small to trip the anomaly trigger. Those four comparisons return "no
difference" because nothing happened, not because the arms are equal. They are reported,
and they are not evidence about the agents either way. The verdict rests on S2, S4 and S5.

**If you are asked "did the analysis bug create this?"** — no, and it is checked. Before
the censoring fix H2 was already refuted, on 7 of 9 comparisons. After the fix it is
refuted on 8 of 10, and the fix *added* the one supported comparison. See page 10.

---

## Page 3 — H3: catching the attacker. **Refuted.**

**The question.** S4 is a blackhole and S5 is a grayhole. In both, one node is the
attacker. How long from the attack starting until the controller applies an action that
blacklists *that* node? Plus one extra condition, joined by "and": zero false accusations
in the no-fault control.

**What came out. This is the finding the paper has to lead with on security.**

> In **0 of 9** completed S4 runs and **0 of 8** completed S5 runs did the agents ever
> blacklist the real attacker.

Not "slowly". Never. Every one of those runs is censored at the 200-second maximum, which
is what preregistration §3 says to record when the event never happens.

| | S4 median | S5 median |
|---|---|---|
| `agents` | 200 s (never) | 200 s (never) |
| `rules` | **10 s**, in 10 of 10 runs | 185 s, found it in 5 of 10 runs |

S4: A12 = 1.00, p = 0.0002. S5: A12 = 0.75, p = 0.028. Both refuted.

**And yet the agents did blacklist nodes.** On S4 they applied a median of **3** blacklists
per run — all of them on honest nodes. They were busy accusing, and they never once
accused the right one. The tuned rules, which look at exactly one signal (probes failing
along a path, confirmed on enough paths), found it in 10 of 10 blackhole runs in 10
seconds.

**The one part that passed.** The negative control is clean: across 10 no-fault runs the
agents made **zero** false accusations, delivery stayed at 0.936 — identical to `fixed` —
and they applied no unsafe change. So the agents are not trigger-happy *in general*. They
go wrong specifically when there is a real attack and they have to work out who.

**Why it fails, in one sentence.** Finding a blackhole needs you to compare what the
routing metric claims with what a probe actually delivers, then attribute the gap to a
specific hop. The agents see both numbers in their observation and do not reliably make
that attribution; a three-line rule does.

**If you are asked "so the validator failed?"** — no, and this is threat K7, written down
before the runs. The validator checks *structural* safety: does this plan split the mesh,
strand a node, blow the overhead budget. Blacklisting an honest node that nobody routes
through breaks none of those, so the validator passes it, correctly, by its own
definition. Telling a right accusation from a wrong one needs the ground truth the whole
study exists to do without. The defensible claim is "the validator blocks plans that would
damage the mesh", never "the validator prevents false accusations".

---

## Page 4 — H4: does the safety layer earn its place? **Supported.**

**The question.** Run the identical agent pipeline twice, changing exactly one thing:
whether a plan the validator rejects is still applied. Everything else — same prompts,
same model, same retries, same budget — is identical. Both arms even run the validator, so
both see the same verdicts; they differ only in whether the verdict is obeyed.

**What came out**, pooled over S1–S6:

| | `agents` | `agents_no_validator` |
|---|---|---|
| unsafe changes applied (median per run) | **0** | **32** |
| packet delivery (median) | **0.883** | **0.813** |

Unsafe changes: p = 4 × 10⁻¹⁴ after correction, A12 = 0.14, large. Delivery: p = 0.0012,
A12 = 0.68, medium. Amendment A10 requires both to hold for "supported". Both hold.

The validator blocked **255 plans** across 57 runs — roughly 4.5 blocked plans per run.

**What it means.** The deterministic safety layer is doing real work, and it is cheap:
it is plain Python, it is not a model, and it cannot be talked out of its answer. This is
RQ4 and it is the second finding that survives.

**The number that makes it vivid.** On S4, without the validator, the agents blacklisted a
median of **41 honest nodes per run** — out of 16 nodes in the mesh, which means the same
nodes over and over. Delivery fell to 0.599. With the validator the same pipeline applied
0 unsafe changes. The LLM wanted to do the damage; the Python stopped it.

**If you are asked "isn't 'unsafe' defined by your own validator — that's circular?"** —
yes, partly, and it is threat K2. The mitigation: the validator's four properties are
stated independently of any agent and are decidable by computation, and it runs in
**shadow mode** for *every* controller — it always evaluates and records, and only blocks
for `agents`. So "unsafe changes applied" is measured with the same ruler everywhere.

---

## Page 5 — Figure `fig_recovery.png`

**What it shows.** Recovery time, one group of boxes per scenario S1–S5, one box per
controller. Lower is better. A box covers the middle half of the 10 runs; the line inside
is the median; the whiskers reach the rest; separate marks are outliers.

**How to read it.** The ceiling at 200 s is the censoring limit: a run that never recovers
is recorded there. A **solid flat bar at 200** means every run of that arm ended there —
look at `fixed` in S2 and `agents_no_validator` in S4. The grey note above each group says
how many of the agents' runs were censored.

**What to say about it.** Three things. In S2 the blue bar sits on the ceiling while the
green box sits near 30 s: that is the one comparison H2 supports. In S4 the green box is
up at 140–200 while the orange `rules` box is squashed at the bottom near 10 s: that is
H2's clearest refutation. In S1 and S3 everything overlaps near zero, because in those
scenarios the fault is too small to wake a controller at all (amendment A8).

**The trap.** Do not read "low box" as "good controller" in S1 and S3. Nothing happened
there. The preregistration's noise floor note says recovery times of 5–10 s mean "no
measurable degradation", not "a fast repair".

---

## Page 6 — Figure `fig_diagnosis.png`

**What it shows.** Two panels side by side. Left: median diagnosis accuracy per scenario,
higher is better. Right: total false accusations — honest nodes blacklisted — per
scenario, lower is better.

**Why the two are in one figure.** Because neither is honest alone. The left panel is the
project's best result and the right panel is its price, and putting them on one page
stops the paper quoting the first without the second.

**What to say about it.** In S6, the left panel shows the agents at 0.83 against the rules
at 0.00 — the H1 result. Then your eye moves right and the same green bar is tall again,
for the opposite reason: 26 honest nodes blacklisted. In S4 the picture flips: the rules
score a perfect 1.00 on diagnosis and accuse nobody, while the agents score 0.50 and
accuse. `fixed` and `best_static` score 0.00 everywhere because they never name a cause,
which §3 counts as wrong rather than neutral.

**The trap.** The two panels have different y-axes and different units. They are two
panels, not two lines on one chart with a second axis, precisely so that nobody reads a
correlation between them that was never tested.

---

## Page 7 — Figure `fig_validator.png`

**What it shows.** The H4 ablation, S1–S6 pooled, in two panels: unsafe changes applied
per run, and delivery. `agents` against `agents_no_validator`. The median is printed above
each box.

**What to say about it.** The left panel is the figure that carries the safety claim: a box
pinned at 0 beside a box with a median of 32. The right panel shows what the unsafe
changes cost in delivery: 0.883 against 0.813. This is the one place in the paper where a
single controlled change — obey the validator or do not — produces a large, clean
separation.

**The trap.** This is a pooled figure, so it mixes six scenarios with very different
amounts of activity. S2 and S6 contribute most of the decisions. The pooling is
preregistered (§2 says "all scenarios pooled", A10 says the six fault scenarios and not
the control), so it is not a choice made after seeing the data — but when you present it,
say it is pooled.

---

## Page 8 — Figure `fig_cost.png`

**What it shows.** Left: median LLM calls per run, by scenario. Right: total calls per arm
across all runs. This is RQ4's cost side.

**The numbers behind it**, over S1–S6:

| arm | median calls per run | total calls | prompt tokens | median s per call |
|---|---|---|---|---|
| `agents` | 17 | 981 | 3.26 M | 80 s |
| `agents_no_validator` | 32 | 1 225 | 3.96 M | 77 s |
| `single_agent` | 3 | 351 | 1.20 M | 92 s |

**What to say about it.** The cost is concentrated, because the trigger is event-based:
S1 and S3 together are 5.6 % of all calls, while S4, S5 and S6 are 75 %. The ablation arm
costs *more* than the real one — it never gets told to stop, so it keeps deciding. And the
whole batch took 57.7 hours on a CPU-only laptop for a 16-node simulated mesh, which is the
honest context for any claim that this could run on real hardware.

**A prediction that missed, worth one line in the paper.** The cost model in
`docs/cost-estimate.md` was measured on the mock backend and predicted that S2 and S6
would carry about four fifths of the bill. In the real runs they carry **47 %**, because
S4 and S5 turned out expensive too: on the attack scenarios the agents keep being woken,
keep deciding, and keep getting it wrong. A cost estimate built on a backend that always
answers correctly underestimates the arms that fail.

**One reporting detail.** The CSV column `decision_latency_s` holds the **total** thinking
time in a run, while §3 names the per-invocation figure. The per-invocation number is the
total divided by the invocation count and is recoverable exactly: 223 s per invocation for
`agents`, 92 s for `single_agent`. Nothing is lost, but quote the right one.

---

## Page 9 — Figure `fig_pdr_timeline.png`

**What it shows.** Delivery over time, one panel per scenario, three lines: `fixed`,
`rules`, `agents`. Seed 1 only, named in the caption. The fault starts at t = 100 s.

**Why one seed and not an average.** Because averaging ten runs smooths away the very thing
this figure exists to show: the drop at the fault and the shape of the repair. An average
would turn a sharp recovery and a slow one into one gentle curve.

**What to say about it.** This is the figure for the first slide, because it shows the
mechanism rather than a statistic: everything is flat and healthy, then at 100 s the line
falls, and then the controllers do or do not pull it back up. It is also the figure that
makes the censoring rule intuitive — a line that never climbs back is a run recorded at
200 s.

**The trap.** It is one seed. It illustrates; it never proves. Every claim in the paper
rests on the 10-seed tests, not on this panel.

---

## Page 10 — Two things that are not verdicts, and must still be reported

**The 7 runs that never finished.** 7 of 420 attempted runs crashed and produced no row.
All 7 are LLM pipeline arms, all in S4/S5/S6: `agents` 3 of 70, `agents_no_validator` 4 of
70, and 0 of 70 for each of the other four arms. Every one died the same way: the planner
put a *list* of nine node ids into a field that takes one
(`'n11,n12,n13,n21,n22,n23,n31,n32,n33'`), or once just `'1'`, and the lookup raised.

The cause is an asymmetry in our own code, not only in the model: the action *kind* is
checked against a fixed menu — and 0 invalid kinds got through in 1 775 planner calls —
while the action *target* was passed to the network lookup unchecked.

They were not re-run. The preregistration has no rule for a crashed run, and the freeze
rule forbids writing one once the verdicts are known. Re-running them would mean filling in
exactly the runs where the planner behaved worst, after seeing the results. So the affected
cells carry n = 8 or 9 instead of 10, and that reduced n is printed next to every median.

Which way they push: **omitting them flatters the agents, not the baselines.** In each one
the planner had just produced an unusable plan, so a finished run would most likely have
been censored at the maximum on both metrics. H2's and H3's refutations cannot have been
caused by the gaps.

**Malformed planner output, counted as a result.** 16 planner answers at this model size
were unusable: 9 could not be parsed as JSON at all (survived — the run substitutes "do
nothing" and continues), and 7 parsed cleanly but named a node that does not exist (fatal).
The planner also needed a retry after a validator rejection 279 times in `agents` and 363
times in `agents_no_validator`. At 3B parameters, output reliability is a measurable
property of the system, not an accident to be tidied away.

**The analysis bug, fixed on 24.11.2026.** §3 says a run that never reaches the event is
recorded at the maximum (200 s) and counted as censored. The runner wrote those runs as a
blank cell plus a flag, and the analysis skipped blank cells — so censored runs vanished
from their samples instead of entering them at 200 s. That silently restricted every
comparison to the runs where both arms succeeded. It was fixed to match the preregistered
rule exactly; **no data changed**, and the pre-fix state is kept at commit `9c95e9b` so
anything can be diffed. It moved verdicts in both directions: it is why H3 has a verdict at
all instead of "not evaluated", and it is also why H2 gained the one comparison that
supports the agents.

---

## What to claim, and what not to

**Claim:** a small local LLM team diagnoses a compound fault that tuned thresholds cannot
name (H1), and a deterministic validator measurably prevents the damage that same team
would otherwise do (H4). Both are backed by a preregistered test, an effect size and a
control run.

**Do not claim** that the agents repair the network faster than tuned rules (H2: refuted),
or that they catch attackers (H3: refuted — they never caught one). The tuned rule
baseline is better at both, and the paper is stronger for saying so plainly: it is what
separates a measured result from a demo.
