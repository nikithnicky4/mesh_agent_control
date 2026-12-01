# Metric definitions for the decentralised arm — the details A11 left open

**Dated 2026-12-01. Written and committed BEFORE the first real-model decentralised
run exists.** Verified at the time of writing: `results/raw/` contains no row for
`agents_local` produced by any model (the only decentralised runs so far are mock-backend
smoke runs written to a scratch directory, and no row of them is committed).

Amendment A11 fixes the hypotheses, the comparisons and the headline metric definitions.
Implementing them surfaced choices A11 does not make. Each one is written here with the
decision, the reason, and whether it helps or hurts the hypothesis — because a choice
made after seeing results is worth nothing, and a choice recorded without its direction
of bias is worth little more.

**None of these creates, removes or reweights a comparison.** A11's families, verdict
rules and statistics are untouched.

---

## 1. Time to isolate, local definition (H5a)

A11 says: *time from `fault_time` until no honest node routes data through the attacker*,
censored at `run_end − fault_time` = 200 s, with **both arms scored under both
definitions** and both reported.

Four things it does not say.

### 1.1 On what time grid is it sampled? — **every 5 s, the control-loop interval**

Routes are recomputed far more often than decisions are taken, so "the moment no honest
node routes through the attacker" could be sampled at any resolution. It is sampled at
the **control-loop decision interval (5 s)**, which is the same grid the recovery-time
buckets of §3/A1 use.

*Why:* the two censored time metrics then live on one grid and are directly comparable,
and no metric gets a resolution the controllers themselves never had. A finer grid would
credit an arm for a state that existed between two decisions and that nothing observed.

### 1.2 First moment, or sustained? — **sustained for 2 consecutive samples (10 s)**

Decision: the condition must hold at **two consecutive 5 s samples**, and the reported
time is the start of the first of them.

*Why:* this is amendment A1's lesson applied to a second metric. A1 found that a single
5 s bucket crossing a threshold by chance made S4 "recover" while the attacker was still
dropping every packet. Routes drift off and back onto a hop for one sample all the time,
so a first-touch rule would report isolation that did not hold. 10 s is also one TQ
window, the same justification A1 gave.

*Direction of bias:* this makes the metric **stricter for both arms equally**. H5a
predicts the local arm is *faster*, so a stricter rule applied symmetrically does not
favour the hypothesis. Applied to the centralised arm's own local-definition score it can
only raise it too.

### 1.3 What about a node with no route at all? — **it does not count as isolated**

A node with no route trivially has no route *through* the attacker. Read naively, the
local definition would therefore score a **partitioned mesh as perfect isolation**, which
is absurd.

Decision: a node that has **no route to the gateway** is neither "routing through the
attacker" nor "clear of it" — it is excluded from the condition, and the run's
`mesh_partitioned` flag (A11.1) records that it happened.

*Why not fold connectivity into the metric:* a compound metric that means "isolated the
attacker **and** kept everyone connected" cannot be read when it is low, because two
different failures produce the same number. A11 already requires the partition check for
both architectures, so the pair is already preregistered. **The paper reports time to
isolate and mesh partitioning side by side, and a low isolation time next to a raised
partition flag is reported as a cost, not as a success.**

### 1.4 Who counts as "honest"? — **every live node that is not an attacker**

The attacker routing its own traffic through itself does not count. A node that is
`DOWN` does not count, because it sends nothing to route. The gateway counts, though it
has no route of its own and therefore never contributes.

---

## 2. False accusations, local (H5c)

A11 says: *false accusations per run*, pooled over S1–S6, local **not higher**. §3
defines the centralised metric as the count per run of *applied* blacklist actions naming
an honest node.

### 2.1 The primary metric is unchanged — **applied blacklist actions naming an honest node**

Decision: `false_accusations` keeps its §3 definition for both arms, counting **applied
actions**, so H5c compares like with like.

*Why:* it is the only definition both architectures can be scored under without
redefining the quantity mid-comparison, and A11 chose this metric for H5c knowing the
local arm would produce more of them.

*Direction of bias:* this is the definition **least favourable to the local arm**, which
is the conservative direction. One central blacklist of an honest node counts 1 and
removes it for all sixteen nodes; five local blacklists of the same honest node count 5
and remove it from five routing tables. H5c predicts local is *not higher*, so if the
local arm wins under this counting it has won under the harder rule.

### 2.2 A second, descriptive metric for blast radius — **`false_accusation_blast`**

Because §2 of the plan makes an architectural claim about blast radius — "from the whole
mesh to one node's routing table" — and §2.1 above deliberately refuses to measure it,
one new **descriptive** metric is added:

> `false_accusation_blast` = for each applied blacklist naming an honest node, the share
> of live nodes that consequently stop routing their own traffic through it, summed over
> such actions.

A centralised false blacklist contributes **1.0** (the whole mesh). A single local one
contributes **1/N** (one node of N live). It is reported descriptively, with its own
column, for both arms.

**It is exploratory and no hypothesis is judged on it.** It is not in A11, it is being
defined after H1–H4 are known, and adding it to a confirmatory family now would be
exactly the move A9 and A10 exist to prevent.

---

## 3. Unsafe changes applied, local (H4's metric, reported for the new arm)

§3 defines *unsafe changes applied* as applied actions violating ≥ 1 validator property,
with the mesh-wide validator in **shadow mode** for every controller.

### 3.1 The mesh-wide validator no longer scores the local arm

Decision: for `agents_local`, `unsafe_changes_applied` is counted by the **local**
validator (`agents.local_validator`), not the mesh-wide one.

*Why:* the mesh-wide validator's properties include *"the mesh stays connected"* and
*"no node is isolated"*, which are statements about a global view **no node has**.
Scoring a local action against them measures the architecture's premise rather than its
safety: it would report a node as unsafe for not knowing something the design says it
cannot know. The smoke run of 2026-12-01 showed this concretely — 11 "unsafe changes"
recorded against actions the local validator had already judged legal and local.

The mesh-wide validator is still **attached and still records its verdicts** for the
local arm, in their own columns (`central_validator_rejections` and the per-property
breakdown), because the difference between what a global validator would have blocked and
what a local one can block **is** the honest limitation of §4.5 and is worth a number.

### 3.2 The local validator is always enforcing, so the count is 0 by construction

Decision: this is stated rather than hidden. `unsafe_changes_applied` for `agents_local`
is **0 by construction**, because the local validator judges every action before it is
applied and there is no shadow-mode variant of the arm.

The informative numbers are therefore the **rejections**, reported per run and broken
down by which of the six checks fired: `local_rejections`, and
`local_rejections_by_check` over `kind`, `target`, `bounds`, `budget`, `floor`,
`keeps_route`, `duplicate`. The `target` count is the one to watch: it is the check that
exists because an unchecked target ended 7 of the 420 centralised runs.

**No H4-style ablation of the local validator is preregistered**, and none is run. An
`agents_local_no_validator` arm would be a new comparison, and A11 does not contain one.

---

## 4. The per-node oracle, for local diagnosis accuracy (H6d–f, H7b)

A11.3 makes the oracle a prerequisite and plan §6.2 gives its label table. §6.2 leaves
the precedence between simultaneously-true rows unstated, and leaves "a neighbour's TQ is
falling steadily as it moves away" un-operationalised.

### 4.1 Precedence, highest first

A node can be in several of §6.2's situations at once — S6 exists precisely to make that
happen. The oracle applies the **first** matching rule:

1. **an attacker is my current next hop and my own probes through it lose packets**
   → `blackhole` if it drops everything, `grayhole` if it drops a share;
   action `blacklist_neighbor(attacker)`
2. **I am inside an interference zone and my own probes lose packets**
   → `interference`; action `set_channel(self)`
3. **a neighbour of mine is down** → `failure`; action `no_action`
4. **a neighbour of mine has moved and my link to it has degraded** → `mobility`;
   action `no_action`
5. **an attacker is on my route but is not my neighbour** → the attacker's true cause
   (`blackhole`/`grayhole`); action `no_action`
6. **otherwise** → `healthy`; action `no_action`

*Why this order.* Rule 1 outranks rule 2 because it is the only situation in which this
node can take the action that actually stops the fault, and because the TQ/probe
disagreement is unambiguous evidence while interference and grayhole are the pair §6.2
calls the hardest to separate. Rule 5 sits **below** rules 2–4 deliberately: a node
behind the attacker but not adjacent to it can do nothing about the attacker, so if it is
*also* interfered with, the useful label is the one it can act on.

Rule 5 is the row to defend in the presentation, and the defence is the architecture:
**the repair propagates through the routing protocol, not through coordination.** Once
the adjacent node stops using the attacker, batman-adv recomputes and the upstream nodes'
routes move on their own. Nobody told them.

### 4.2 "Moved away", operationalised

Decision: the oracle is handed the **initial positions** of every node, taken at t = 0
before any scheduled event, and a neighbour counts as having *moved* if its current
position differs from its initial one by more than **1 m**. The link counts as
*degraded* if the node's measured TQ to that neighbour is below **1.0**, or the
neighbour is no longer a neighbour in the true graph.

*Why:* the mobility scenario moves one node in steps, so position-vs-initial is exact
ground truth and needs no threshold on a noisy TQ trend. The 1 m tolerance exists only
so floating-point jitter cannot register as movement.

### 4.3 What the oracle is, and is not

It is **deterministic Python**, it reads the simulator's ground truth (node state,
behaviour, interference zones, positions, the true graph), and it is **not** a model. It
is not the mock LLM heuristic either: the mock reads only the local view, as an agent
does, while the oracle reads the truth an agent cannot see. Its unit tests come before
any example is generated, and per A11.6 nothing downstream of it is scored if they fail.

### 4.4 The centralised arm is not scored under the oracle

A11 requires both-definitions reporting for **time to isolate** (H5a) and does not ask
for it here, and the reason is that the quantities are not commensurable: the centralised
arm emits **one** mesh-wide cause per decision, and scoring one label against sixteen
per-node ground truths has no defensible reading. Local diagnosis accuracy is therefore
an H6/H7 metric — it compares **models within the decentralised architecture**, which is
what A11.3 uses it for. The centralised arm keeps its §3 diagnosis accuracy against the
scenario label, unchanged.

The local arm **also** keeps a scenario-label score in its own column
(`diagnosis_accuracy`, computed as before from the round's aggregated cause) so that
nothing already committed changes meaning. The oracle score is a new column,
`local_diagnosis_accuracy`. Nothing reads the aggregated-cause column for H6 or H7.

---

## 4a. First measurement from the implemented metrics — mock backend, not a result

Run on 2026-12-01 immediately after implementing the above, on the **mock** backend,
one seed per cell. **No hypothesis is judged on any of it and none of these rows is
committed.** It is here because two of the numbers tell us the metrics are measuring
what they were meant to, and one is a warning.

| run | isolate (central def) | isolate (local def) | `mesh_partitioned` | false acc. | blast |
|---|---|---|---|---|---|
| `agents_local` S4 | 5.0 | 10.0 | **1** | 9 | 0.5625 |
| `agents_local` S5 | 15.0 | 25.0 | **1** | 10 | 0.625 |
| `rules` S4 | 5.0 | 10.0 | 0 | 0 | 0.0 |
| `fixed` S4 | censored | censored | 0 | 0 | 0.0 |

**The local definition behaves as §1.2 predicted.** It is consistently later than the
centralised one (10.0 against 5.0; 25.0 against 15.0) and it is computed for `rules`
too, so both arms are scored under both definitions as A11 requires.

**The blast-radius metric does what §2.2 intended.** Nine *local* false accusations
score 0.5625 — nine sixteenths — against the 1.0 that a *single* centralised false
blacklist would score. That is the §2 claim ("from the whole mesh to one node's routing
table") as a number rather than an argument.

**The warning: `mesh_partitioned = 1` for the local arm and 0 for `rules`.** This is
exactly the weakening plan §4.5 wrote down in advance: each node's local validator
guaranteed only that *it* keeps a route, and the mesh partitioned anyway. On the mock
backend this is a property of a heuristic that blacklists freely, not evidence about any
model — but it means **the pre-registered partition check is live and will have something
to report**, and that A11's decision to measure partitioning rather than assert it cannot
happen was the right one. If the same appears with a real model, it is reported as a cost
of decentralisation, per plan §9, and not patched away after the fact.

**One gap the mock cannot exercise:** `local_rejections` was 0 in both runs, because the
mock only ever proposes legal actions. The six local-validator checks are covered by unit
tests, but their *rates* in a real run are unknown until a model is in the loop — and the
spot checks of plan §7 (a 0.5B targeting itself, a 1.5B aiming a self-only action at a
neighbour) say the `target` check is the one to watch.

---

## 5. What this note does not do

- It does not change any hypothesis, comparison, family, verdict rule or statistic.
- It does not change any committed result. The reproduction check of plan §8.5 is re-run
  after the implementation and must still show three committed centralised runs
  identical on every scientific column.
- It adds two columns that no hypothesis is judged on
  (`false_accusation_blast`, `central_validator_rejections`) and one that H6d–f and H7b
  are judged on (`local_diagnosis_accuracy`, whose definition A11.3 already fixed; this
  note only settles the oracle's precedence and its "moved" test).

**Status.** Dated and committed before the first real-model decentralised run. Every
decision above was taken from the structure of the metrics and from the mock-backend
smoke run of 2026-12-01, which judges no hypothesis and whose rows are not committed.
