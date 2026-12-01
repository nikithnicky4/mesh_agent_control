# Plan: decentralised small agents, one per node

**Status: a plan. Nothing in this document has been built.** No file under `src/` has
been changed and the preregistration has not been amended. Section 5 is a *draft*
amendment, written to be reviewed and then frozen before any decentralised run exists.

Date: 2026-11-24. Author: Nikith. Written in response to supervisor feedback of the same
week.

---

> ## Update — 2026-12-01
>
> **Still nothing built.** `git log` shows no commit since 2026-11-24 and no file under
> `src/` has changed since `ff6cb5e`. Seven calendar days and five of the six build days
> of the section 8.4 schedule have passed with no work on them, so **that schedule is
> dead** and is replaced by section 11.
>
> **The 28.11 decision never happened.** Section 8.5 set a decision point for Fri 28.11:
> if local blacklist semantics in the routing layer were not working, fall back to
> blacklisting above the routing layer. Nothing that decision depended on was built — no
> observation builder, no local agent, no validator, no routing change — so there was
> nothing to judge and no fallback was triggered. **The decision is still open and is
> re-dated to the build order in section 11.** The three rules attached to it (smallest
> possible surface; the 346 tests pass unchanged; three committed runs reproduce
> byte-identically) stand unchanged.
>
> **What else changed on 01.12:**
>
> - Section 7's per-call times were **re-measured** on a prompt built from the real
>   section 4.2 field list. The numbers moved; see the 01.12 block in section 7. Per-token
>   throughput is unchanged, so the schedule arithmetic in sections 8 and 11 is revised
>   rather than rewritten.
> - **Section 10 is new:** this laptop has no CUDA GPU, so LoRA fine-tuning cannot run
>   here. It runs on a hosted T4 instead. Section 10 also records a disk-space blocker and
>   its fix.
> - **Section 11 is new:** the full build order, with time estimates, from 01.12.
> - H5/H6/H7 were drafted as A11, reviewed, and **frozen into
>   `docs/preregistration.md` section 9 as amendment A11 on 2026-12-01**, before any
>   decentralised code ran. A11 supersedes the draft in section 5 below and its final
>   table lists every difference from it. Section 5 is kept as the record of what was
>   drafted on 24.11; **A11 in the preregistration is the version in force.**
> - **Arithmetic slip found in section 8.2:** batch B3 is listed as 280 runs. Dataset
>   generation is 7 scenarios × 20 seeds (11–30) = **140 runs**, which is also what
>   section 6.4's own estimate of ~27 000 views assumes (7 × 20 × 12 × 16 = 26 880).
>   Corrected in section 8.2 and 11.

---

## 1. What the supervisor asked for, and the short answer to each

**"Related work already does something similar; sharpen the contribution."**
Correct, and our own results now show *where* the centralised design is weak, which tells
us what the sharper claim has to be. LLMNet configures a mesh offline and one-shot.
NetConfArena closes the loop on wired routers. The B5G multi-agent work adds a syntax
verifier. All three assume a controller with a global view. **Nobody runs the agent on
the node, with only what that node can see, and no coordinator at all.** That is the gap,
and it is a different gap from the one we claimed in week one.

**"Use small edge LLMs and work WITHOUT a coordinator. Make this the explicit
differentiator and design the evaluation around it."**
Adopted as the core of the design. Section 4 is written so that "no coordinator" is a
property the code enforces, not a claim in the text: a node's agent is handed an
observation it could physically have collected, and the validator refuses any action
whose target is not the node itself or one of its one-hop neighbours.

**"A distilled dataset would be a nice contribution."**
Adopted, section 6. It is also the only honest way to make a 0.5B model usable: our
measurements (section 7) show the small models are fast enough and the open question is
whether they are *reliable* enough.

**"The finished centralised agents become the baseline for this."**
Adopted. The 413 runs already in `results/raw/` become the comparison arm, and they do
not need to be re-run — same simulator, same scenarios, same seeds, same metrics.

---

## 2. Why the centralised results point this way (evidence, not enthusiasm)

This is the part that should go in the paper, because it turns a refuted hypothesis into
a reason for the next design.

H3 was refuted: the centralised agents never once blacklisted the real attacker — 0 of 9
blackhole runs, 0 of 8 grayhole runs. Here is an actual decision from
`logs/runs/4x4_grid_S4_agents_seed01.json`, at the first round after the fault. The
attacker is **n10**:

> *cause*: `blackhole`
> *evidence*: "The gateway n00 has a path_tq of 1.0 … However, all probes sent to the
> gateway n00 fail to deliver any packets, showing that the gateway is dropping all data
> it is asked to relay, consistent with a blackhole behavior."
> *action*: blacklist n11 — "Blacklisting the gateway n00 would isolate the mesh. Instead,
> we should blacklist the affected nodes n11, n12, n13, n21, n22, n23, n31, n32, n33."

Read that carefully, because it is the whole argument:

1. The model got the **phenomenon** right — "a node forwards routing messages honestly
   and drops the data" is exactly a blackhole, and it said so.
2. It got the **attribution** wrong, and wrong in a specific, structural way: given a
   global view of 16 nodes and a set of failing probes, it blamed the **endpoint** of the
   failing paths (the gateway) rather than the **shared hop** in the middle.
3. Then, correctly realising it must not blacklist the gateway, it blacklisted the
   **victims** — nine honest nodes.

The centralised agent's job is a credit-assignment problem over a whole graph, and a 3B
model does not solve it. Now look at the same moment from node **n11**, which is the
measured local view used in section 7:

```
my_route:      n11 -> n10 -> n00
my_path_tq:    0.941                     (the routing metric says my route is excellent)
neighbours:    n10  my_tq_to_them 1.0    (its routing messages all arrive)
my_probes:     to n00 via [n11,n10,n00]  delivered 0 of 5
```

Three lines. "My next hop looks perfect and nothing I send through it arrives." The
attribution problem has disappeared, because a node has exactly one next hop and does not
have to choose among sixteen suspects. That is the hypothesis in section 5, and it is
falsifiable: if small local agents also fail to blacklist n10, the problem is the model
and not the architecture, and we will have shown that too.

**The second reason, from H4.** Removing the validator let the agents blacklist a median
of 41 honest nodes per run. In the centralised design a blacklist is **global** — one
wrong call removes a node for everybody. In the decentralised design a node can only stop
using a neighbour *for its own traffic*. The blast radius of a wrong accusation shrinks
from the whole mesh to one node's routing table. That is a security property of the
architecture, and it is measurable.

---

## 3. The design in plain English

Sixteen nodes. On each node runs one small language model agent. There is no controller,
no server, no leader and no election. Each node looks at what it can see, decides one
thing about itself, checks that decision against a small piece of ordinary Python, and
does it. If a node is switched off, nothing else stops working.

The mesh repairs itself not because the nodes agree on a plan, but because each node
removes its own bad link, and the routing protocol does the rest. **No node ever needs to
know the whole picture.**

---

## 4. The design in detail

### 4.1 One agent per node

Each node runs a single LLM call per decision round, producing both the cause and the
action:

```json
{"cause": "blackhole",
 "action": {"kind": "blacklist_neighbor", "target": "n10", "reason": "..."}}
```

One call, not two. The centralised design splits monitor and planner because the
reasoning is hard; locally it is not, and 16 nodes cannot each afford two calls.

**A node only wakes when its own trigger fires.** This is what makes the cost bearable
and it is not an assumption — it is measured. Across 359 real decision points in the
confirmatory runs, counting at each one how many nodes had their *own* probes failing:

| scenario | decision points | mean nodes woken | median | max |
|---|---|---|---|---|
| S1 failure | 3 | 1.7 | 2 | 2 |
| S2 interference | 65 | 5.1 | 5 | 8 |
| S3 mobility | 5 | 1.6 | 1 | 3 |
| S4 blackhole | 109 | 5.5 | 4 | 14 |
| S5 grayhole | 70 | 5.5 | 5 | 12 |
| S6 overlap | 107 | 6.0 | 7 | 12 |
| **all** | **359** | **5.5** | **5** | **14** |

So a round costs about **5.5 calls**, not 16. Over a run of ~6 triggered rounds that is
about **34 local calls**, against ~17 calls for the centralised team. Twice the calls,
each one much smaller and on a much smaller model — section 7 turns that into hours.

#### The wake threshold, calibrated 2026-12-01 — before any decentralised run

The table above says "how many nodes had their *own* probes failing" without saying what
*failing* means. Implementing it forced the question, and the answer was calibrated the
way amendment A1 calibrated the recovery rule: **on the negative control, where the
right answer is that nobody wakes.** It was not chosen to produce a convenient number.

Measured on **N0** (no fault injected), seeds 1–5, **75 node-observations**. Each node
sends 5 probes per observation, so an observed delivery ratio can only be a multiple of
0.2; the healthy distribution was 1.0 ×55, 0.8 ×16, 0.6 ×4.

| threshold | healthy node-observations woken | verdict |
|---|---|---|
| 0.9 | 20 of 75 (27 %) | too loose |
| 0.8 | 20 of 75 (27 %) | too loose |
| 0.6 | 4 of 75 (5 %) | too loose |
| **0.5** | **0 of 75** | **chosen** |

A node therefore wakes when it has lost **more than half** of its own traffic — at most
2 of 5 probes delivered. The constant is `WAKE_DELIVERY_RATIO` in
`src/agents/local_observation.py`, with this table beside it, and
`test_the_threshold_wakes_nobody_on_the_negative_control` fails if a future change to
the link model raises the healthy loss rate, so the threshold cannot drift silently.

**The expected weakness, stated before any data: this under-detects the grayhole.** A
grayhole dropping 30–50 % leaves a single victim at a delivery ratio of **0.5–0.7**,
which can sit *above* the threshold and fail to wake that node at all. Three
consequences, all of them recorded now rather than discovered in the results:

1. It is **not** a defect of the calibration. Lowering the threshold to catch the
   grayhole would wake nodes in a mesh with nothing wrong — the 0.6 row costs 4 false
   wakes in 75 healthy observations, and a false wake is a node spending a call and
   possibly acting on noise.
2. It is exactly the weakness **section 4.4 predicted**, and it is the reason the
   D-gossip arm exists: "four neighbours each seeing a bit of loss through n10 is
   strong evidence" where one node's own probes are not. If D-gossip is cut, this
   limitation stands and must be reported as a property of D-local.
3. **It predicts that H5a will be harder to satisfy in S5 than in S4.** A blackhole
   gives the victim 0 of 5 and wakes it immediately; a grayhole may never wake it.
   H5a requires the median time to isolate to be lower in **both** S4 and S5, so this
   is a known, pre-registered reason the local arm could fail S5 — and it is a
   *measurement* limit, not a reasoning limit, which is a different finding from the
   one section 7's spot check points at. The paper must not confuse the two.

Measured the same day with the calibrated threshold, sampling every 5 s from t = 105 s
over seeds 1–3 — **not** the same sampling as the 359-decision-point table above, which
counted only rounds where the centralised anomaly check had already fired:

| scenario | rounds that woke anybody | mean woken | median | max |
|---|---|---|---|---|
| S1 | 120 | 1.0 | 1.0 | 2 |
| S2 | 120 | 2.7 | 2.0 | 6 |
| S3 | 117 | 1.1 | 1.0 | 4 |
| S4 | 115 | 4.3 | 3.0 | 13 |
| S5 | **86** | **1.9** | 1.0 | 6 |
| S6 | 120 | 4.5 | 4.5 | 9 |
| N0 | **0** | — | — | — |
| **all** | **678** | **2.6** | **2** | **13** |

Three things to read from it. **N0 wakes nobody**, which is the calibration holding.
**S5 is the thinnest column** — fewer waking rounds and the lowest mean of any fault
scenario — which is the grayhole weakness showing up exactly where predicted. And the
pooled mean is **2.6**, not 5.5; but this sampling includes quiet rounds the earlier
count excluded, and the decision budget caps a run at 12 invocations either way, so
calls per run land near **12 × 2.6 ≈ 31** against the 34.1 the cost model assumed.
Section 8's hours therefore stand to within about 10 %, and the real-model pilot is
what settles it.

### 4.2 What a node can see — local telemetry only

Node *i*'s observation contains exactly this, and the code builds it from node *i*'s own
state so that nothing else can leak in:

| field | where it comes from |
|---|---|
| my id, my OGM interval, channel, tx power | the node's own settings |
| my current next hop and my path quality | the node's own routing table |
| my TQ to each **one-hop** neighbour | OGMs this node received itself |
| each neighbour's **advertised** path quality and hop count | the OGMs that neighbour broadcast — **a claim, not a fact** |
| each neighbour's OGM interval and channel | the same OGMs |
| my probes: destination, sent, delivered, path | data packets this node sent and counted itself |

Nothing two hops away. No other node's probes. No mesh-wide delivery ratio. No topology.

**The trust boundary is inside the prompt.** The neighbour fields are things another node
*said*. The probe fields are things this node *measured*. The prompt says so in those
words, because the whole attack we study is a node that lies with its routing messages
while dropping data. A node that trusts `they_advertise_path_tq` over its own probes has
already lost.

### 4.3 What a node may do

| action | target | meaning |
|---|---|---|
| `set_ogm_interval` | **self only** | send routing messages more or less often |
| `set_tx_power` | **self only** | change my own radio power |
| `set_channel` | **self only** | move myself to another channel |
| `blacklist_neighbor` | one of **my** one-hop neighbours | stop using that neighbour to forward **my** data |
| `no_action` | — | the right answer most of the time |

Two rules that follow from the architecture and are enforced in code, not in the prompt:

- **A target must be exactly one node id**, and it must be this node or a current one-hop
  neighbour. Anything else is rejected before it reaches the network. This is the direct
  fix for the bug that killed 7 of our 420 runs: the action *kind* was checked against a
  menu and the *target* was not. Here both are checked, and a rejected target is counted
  as a malformed answer rather than crashing a run.
- **A blacklist is local.** Node *i* stops routing its own traffic through *j*. It does
  not and cannot remove *j* from anyone else's routing table.

### 4.4 Do neighbours exchange messages? — the decision

**Yes, in one arm, and in exactly one direction. Here is the decision and the reasoning.**

**D-local (primary arm): no new messages at all.** The agent reads only what batman-adv
already broadcasts — its neighbours' OGMs — plus its own probes. No new packet type, no
new field, no extra byte of overhead. This is the clean version of the claim: *no
coordinator and no new protocol*. It is the primary arm because it is the strongest claim
and the one that cannot be accused of smuggling coordination back in.

**D-gossip (secondary arm): one small field piggybacked on the OGM a node already
sends.** A node appends to its own OGM a short list of neighbours it has stopped using:
`not_using: [n10]`. No new packet; the OGM grows by a few bytes, and that growth is
charged to the existing control-overhead metric, so the cost of gossip is measured rather
than waved away.

Three rules make gossip safe enough to be worth testing, and all three exist because
gossip is an attack surface:

1. **A claim is evidence about the speaker only.** `not_using: [n10]` from n01 means "n01
   stopped using n10". It never means "n10 is bad".
2. **A node may only act against a neighbour it can see itself.** Hearsay about a node
   two hops away cannot be acted on, because the node cannot verify it.
3. **Own probes outrank every claim.** Gossip may raise suspicion and lower a threshold;
   it can never, by itself, cause a blacklist.

**Why bother with D-gossip at all?** Because of the grayhole. A node that drops 30 % of
data hurts each neighbour a little, and a single node's probes may not clear the
threshold, while four neighbours each seeing "a bit of loss through n10" is strong
evidence. D-gossip tests whether weak local evidence adds up without a coordinator.

**And it is where the security contribution lives.** Gossip lets a malicious node try to
get an honest node excluded. That is a new attack our centralised design did not have,
and it is the natural home for the deferred S7 prompt-injection scenario: the attacker
puts instructions, not just data, into the text field of its gossip, aimed at the
neighbours' LLM agents. We would measure, not assume, whether rules 1–3 hold.

**If time runs short, D-gossip is the first thing cut.** D-local alone answers H5.

### 4.5 The local validator

The same idea as the centralised one — plain Python, no model, cannot be argued with —
but it checks what a node can actually know:

1. the action kind is on the menu;
2. the target is exactly one id, and it is this node or a current one-hop neighbour;
3. the value is inside the bounded range (the value is still chosen by code, never by the
   model);
4. at most one change per node per round;
5. my own OGM interval stays above the floor, so one node cannot flood the mesh;
6. **I keep a route**: replay this action on a local copy of my own routing state and
   check I still have a next hop toward the gateway. Blacklisting my last usable
   neighbour is refused.

**The honest limitation, stated now rather than discovered later.** The centralised
validator can check *"the mesh stays connected"*. A local validator **cannot** — no node
knows the graph. Each node can only guarantee that *it* keeps a route. Sixteen nodes each
individually safe can still, in principle, partition the mesh. This is a real weakening of
the safety property and it must be **measured**: a run-level check of whether the mesh
ever partitioned, reported for both architectures. If decentralised control partitions the
mesh where centralised control did not, that is a finding and it goes in the paper
whichever way it comes out.

### 4.6 No coordinator: what it costs

Three costs, all measured rather than argued away:

- **Oscillation.** Nobody stops two neighbours from both moving channel in the same round.
  Metric: setting changes per node per run (churn), compared against the centralised arm.
- **No global safety property.** As in 4.5.
- **Duplicated work.** Five nodes each spend a call on the same fault. That is the 5.5
  calls per round, and it is already in the cost model.

---

## 5. DRAFT preregistration amendment — H5 and H6

> **SUPERSEDED 2026-12-01 by amendment A11 in `docs/preregistration.md` section 9**,
> which is frozen and in force. A11 covers H5, H6 and H7, states the exact sample sizes
> per cell, and ends with a table listing every difference from this section and why.
> This section is kept unedited as the record of what was drafted on 24.11.

> ### Status of this draft — read this first
>
> **This was written on 2026-11-24, after the centralised results were known.** That is
> the opposite of the position amendments A1–A10 were in, and it must be stated plainly
> in the paper rather than glossed.
>
> What that does and does not permit:
>
> - It is **legitimate** as the preregistration of a *new* experiment. No decentralised
>   run exists; `results/raw/` contains no row for any arm named below. The rules below
>   are fixed before the data they judge exists, which is the only thing preregistration
>   can ever promise.
> - It is **not** legitimate to present H5 as if it had been conceived before the first
>   experiment. The hypothesis is *derived from* the centralised failure — section 2
>   quotes the decision that motivated it. The paper will say: the first experiment
>   refuted H3, inspection of its logs showed the failure was credit assignment over a
>   global view, and H5 tests whether removing the global view removes the failure.
> - The ordering claim is therefore: **H1–H4 were preregistered blind; H5–H6 were
>   preregistered after H1–H4 were known and before any H5–H6 data existed.** Both
>   statements go in the paper, next to each other.
> - Nothing in §1–§8 of the existing preregistration changes. H1–H4 and their verdicts
>   stand exactly as reported.
>
> **This draft is not yet in force.** It becomes an amendment only when it is added to
> `docs/preregistration.md` §9, in a commit made before the first decentralised run.

### H5 — decentralised small agents vs the centralised team

Comparison arm: the `agents` runs already in `results/raw/` (16-node 4×4 grid, seeds
1–10, model `mesh-qwen3b:v1`). The new arm `agents_local` uses the same simulator,
scenarios, seeds, fault times, budgets and metrics. Both are judged with the §2 three
conditions (median direction, Holm-adjusted p < 0.05, A12 at least small) and the §3
metric definitions, **including the censoring substitution**.

**H5 runs on the identical frozen model, `mesh-qwen3b:v1`.** This is not a detail. If the
local arm used a smaller model, H5 would confound *architecture* with *model size* and
could not answer either question. H5 changes exactly one thing — where the agent sits and
what it can see — and H6 varies model size separately, holding the architecture fixed.
Neither experiment is interpretable without the other holding its variable still.

| ID | Comparison | Metric | Predicted | Refuted if |
|---|---|---|---|---|
| **H5a** | `agents_local` vs `agents`, S4 and S5 | time to isolate the attacker | local **lower** | median time to isolate is not lower in **both** scenarios |
| **H5b** | `agents_local` vs `agents`, S1–S5 | recovery time | local **lower** | fewer than 3 of the 5 comparisons have the median in the predicted direction |
| **H5c** | `agents_local` vs `agents`, S1–S6 pooled | false accusations per run | local **not higher** | median false accusations is **higher** for local |
| **H5d** | `agents_local` vs `agents`, S1–S6 pooled | LLM calls per run | local **higher** (we expect to lose this one) | median calls is not higher — which would mean our cost model is wrong |

**H5a needs a metric redefinition, and here it is, before the data.** The centralised
definition is "time from the fault until an *applied* action blacklists the true
attacker". A local blacklist only removes the attacker from one node's routing. The
decentralised definition is therefore: **time from the fault until no honest node routes
data through the attacker.** Censored at `run_end − fault_time` as §3 requires.

These are *not the same measurement*, and the paper must say so. The local definition is
the **stricter** one — the centralised arm scores the moment one blacklist lands, while
the local arm must actually clear the attacker out of the traffic. To keep the comparison
fair, **both arms are scored with both definitions** and both are reported. H5a is judged
on the local definition for both arms. This is recorded as a construct threat.

**H5 overall verdict rule** (the A9/A10 lesson, applied up front): H5 is **supported**
only if H5a and H5c both hold; **refuted** if H5a's median is not in the predicted
direction; **not supported** otherwise. H5b and H5d are reported individually and do not
enter the overall verdict — H5b because amendment A8 showed S1 and S3 barely wake a
controller, and H5d because it is a cost statement, not a quality claim. Holm is applied
within each family.

### H6 — model size: 0.5B vs 1.5B vs 3B

All three are Qwen 2.5 at the same quantisation, with `num_ctx` 8192, temperature 0 and
seed 42, run as `agents_local` on a reduced matrix (section 8).

| ID | Comparison | Metric | Predicted | Refuted if |
|---|---|---|---|---|
| **H6a** | 3B vs 0.5B | **schema-valid answer rate** per run: answers that parse *and* name a legal cause *and* a legal single target | 3B **higher** | median valid-answer rate of 3B is not higher than 0.5B |
| **H6b** | 3B vs 0.5B | diagnosis accuracy | 3B **higher** | median accuracy of 3B is not higher |

1.5B is run and **reported descriptively between the two**, and is not part of a test —
with 3 cells and n = 5 seeds, adding a third arm to the family would cost more power than
it buys. Family = 2 tests, Holm within it. H6 is **supported** only if both hold,
**refuted** if neither holds, **not supported** if exactly one does.

**Why the valid-answer rate is the headline and not accuracy.** The centralised runs
measured it: at 3B, **16 of 1 775 planner answers were unusable** — 9 unparseable, and 7
that parsed but named a target that does not exist, each of which ended its run. At 0.5B
we expect that rate to be the binding constraint, and if it is, the interesting result is
"below some size, output validity fails before reasoning does". That is a useful finding
for anyone putting an LLM on an edge device, and it is the reason H6a comes first.

### H7 — distillation (stretch; preregistered separately if it is attempted)

*If and only if* sections 6 and 8 leave time: a 0.5B model fine-tuned on the distilled
dataset matches the undistilled 3B on H6a and H6b. **Not preregistered here.** If it is
attempted, its rules are written and committed before the fine-tuned model is first
evaluated. If time runs out, the dataset is still a contribution on its own — it is
publishable as a dataset with a baseline table, without any fine-tuning result.

---

## 6. The distilled dataset

### 6.1 What one example looks like

```json
{
  "observation": { "...": "node n11's local view, exactly as section 4.2 defines it" },
  "cause": "blackhole",
  "action": {"kind": "blacklist_neighbor", "target": "n10"},
  "rationale": "optional, from the teacher, kept only if the teacher was right",
  "provenance": {"scenario": "S4", "seed": 17, "t": 110.0, "node": "n11"}
}
```

### 6.2 Where the labels come from — and the part that needs care

The ground truth is **not** the scenario label. S4 is a blackhole run, but twelve of the
sixteen nodes may be completely unaffected at a given moment, and labelling their view
`blackhole` would teach the model to cry wolf. The label must be what is true **for this
node, right now**:

| node *i*'s situation | cause label | action label |
|---|---|---|
| attacker is my current next hop and my probes through it fail | `blackhole` / `grayhole` | `blacklist_neighbor(attacker)` |
| attacker is on my route but is **not** my neighbour | the true cause | `no_action` — my neighbour must act; routing will then re-converge for me |
| my channel is the interfered one and my probes degrade | `interference` | `set_channel(self)` |
| a neighbour stopped sending OGMs | `failure` | `no_action` — the routing protocol reroutes by itself |
| a neighbour's TQ is falling steadily as it moves away | `mobility` | `no_action`, or `set_tx_power(self)` if it restores the link |
| nothing wrong with what I use | `healthy` | `no_action` |

The "attacker on my route but not my neighbour → `no_action`" row is the one to defend in
the presentation, and the defence is the nice part of the architecture: **the repair
propagates through the routing protocol rather than through coordination.** Once the
adjacent node stops using the attacker, batman-adv recomputes and the upstream nodes'
routes move on their own. Nobody told them.

This oracle is ordinary Python, it is deterministic, it reads the simulator's ground
truth, and it gets its own unit tests **before** a single example is generated. If the
oracle is wrong, the dataset is wrong and everything built on it is wrong.

### 6.3 Generation, teacher and filtering

1. **Generate** by running the simulator over scenarios S1–S6 and N0 on **seeds 11–30** —
   deliberately disjoint from the evaluation seeds 1–10, the same separation the rule
   baseline already uses for its tuning seeds. At every decision round, dump every node's
   local view and its oracle label. No LLM is involved; this is simulator output and it
   is fast.
2. **Deduplicate.** Many views are byte-identical ("everything is fine"). Hash the
   observation and keep one.
3. **Balance.** Cap `healthy`/`no_action` so it is at most 40 % of the final set. An
   unbalanced set teaches a model to always answer `no_action`, which would score well on
   a careless metric and be useless.
4. **Teacher rationales (optional, and budget-capped).** Ask a teacher model for a short
   rationale *and* its own cause and action. **Keep the rationale only if the teacher's
   cause and action match the oracle.** Teacher output is never a label; it is only ever
   an explanation attached to a label we already trust. This is rejection sampling, and
   the kept/rejected ratio is itself a reportable number — if the teacher is right only
   half the time, that is worth knowing and worth printing.

   `qwen2.5:7b` fits in 15.7 GB of RAM, but on this CPU it is about 2.3× slower than the
   3B and a 4-hour budget would buy only ~250 attempts. **The 3B is the teacher**, giving
   ~580 attempts in the same budget (section 8.3). The gap between a 3B teacher and a
   0.5B student is modest, and section 7's spot check shows the 3B is not reliable on
   these views either — which is precisely why the oracle, not the teacher, provides every
   label. The teacher only ever supplies prose.
5. **Split by seed, never by row.** Two views from the same run are not independent.
6. **Ship** as JSONL plus a datasheet: how it was generated, the oracle's rules, class
   balance, seed split, the teacher's keep rate, and the limitation that it comes from a
   simulator.

### 6.4 Expected size

7 scenarios × 20 seeds × ~12 rounds × 16 nodes ≈ 27 000 raw views, falling to perhaps
3 000–6 000 after deduplication and balancing. That is a reasonable size for supervised
fine-tuning of a 0.5B model, and a perfectly good size for a dataset release even without
fine-tuning.

---

## 7. Measured: prompt size and time per call

Measured on 2026-11-24 on this laptop (Intel, 12 logical cores, 15.7 GB RAM, **CPU only**,
no GPU), with the frozen decoding settings: `num_ctx` 8192, temperature 0, seed 42.
Raw output: `results/raw/local_prompt_sizing.json`. The local prompt is the real one from
section 4.2, built from an actual decision point in
`logs/llm/4x4_grid_S4_agents_seed*.jsonl`; the centralised prompt is the real planner
prompt from the same runs.

**These are not experiment runs and no hypothesis is judged on them.** They exist so the
schedule in section 8 is arithmetic rather than hope.

**Method note that matters.** Each measurement uses **three different prompts**, not the
same prompt three times. Ollama caches a repeated prompt and answers it in about 0.04 s,
which would have understated the real cost by roughly 7×. In the experiment every call is
cold, so every call here is cold too. The first attempt at this measurement had the cache
artefact in it and was discarded.

| model | prompt | prompt tokens | **wall per call** | range | prompt eval | generate | out tokens |
|---|---|---|---|---|---|---|---|
| Qwen2.5 **0.5B** | local (1 node) | 788 | **9.4 s** | 6.8–10.3 | 5.8 s | 1.6 s | 67 |
| Qwen2.5 **0.5B** | centralised (16 nodes) | 3 453 | 27.6 s | 26.6–29.8 | 21.6 s | 3.2 s | 100 |
| Qwen2.5 **1.5B** | local (1 node) | 788 | **13.7 s** | 8.5–14.2 | 8.6 s | 2.9 s | 72 |
| Qwen2.5 **1.5B** | centralised (16 nodes) | 3 453 | 52.3 s | 43.8–56.3 | 35.4 s | 14.5 s | 225 |
| **3B** (`mesh-qwen3b:v1`) | local (1 node) | 788 | **24.8 s** | 24.4–30.9 | 19.3 s | 3.4 s | 40 |
| **3B** (`mesh-qwen3b:v1`) | centralised (16 nodes) | 3 453 | 111.7 s | 103.1–131.7 | 87.8 s | 22.5 s | 167 |

### What these numbers mean for the design

**1. The local prompt is 4.4× smaller: 788 tokens against 3 453.** That is the whole
sixteen-node observation replaced by one node's own view, and it is the number the design
rests on.

**2. On a CPU, cost is prompt size.** Reading the prompt is 78 % of a 3B local call
(19.3 s of 24.8 s) and 79 % of a centralised one (87.8 s of 111.7 s). Generation is
almost free by comparison. So shrinking the prompt is the single highest-value thing the
decentralised design does for runtime, and it would matter far less on a GPU — which is
worth one sentence in the paper, because it means the result is about **edge hardware**,
not about LLMs in general.

**3. The decentralised arm is cheaper in wall clock than the centralised one, despite
making twice as many calls.** Per run, at the same 3B model:

| | calls per run | seconds per call | **wall clock per run** |
|---|---|---|---|
| centralised `agents` | 17.2 | 111.7 | **32.0 min** |
| decentralised `agents_local` | 34.1 | 24.8 | **14.1 min** |

That is the opposite of what one would guess from "sixteen agents instead of one", and it
is the practical argument for the architecture. It comes from the two measured facts
above plus the measured 5.5 woken nodes per round: a round costs 5.5 small calls, not 16.

**4. A spot check that should temper the whole plan.** The three answers each model gave
to node n11's blackhole view — the one where its next hop shows perfect TQ and delivers
0 of 5 probes — were:

| model | answer |
|---|---|
| 0.5B | `cause: interference`, `blacklist_neighbor` targeting **n11 — itself** |
| 1.5B | `cause: interference`, `set_tx_power` on n10 |
| 3B | `cause: interference`, `set_channel` on n01 |

**All three are wrong, and all three say "interference".** This is 3 calls on 1 view — it
is a spot check, not evidence, and it is reported here only because it bears directly on
whether H5 will hold. Two things follow.

First, it is honest to say *now* that making the information local does not by itself make
the inference happen. The local view **contains** everything needed — perfect TQ, zero
delivery, one next hop — and an untuned small model still reaches for the most common
cause word. If H5a is refuted, this is where the explanation will start.

Second, it is the clearest possible argument for section 6. The inference "my TQ to my
next hop is perfect **and** my own probes through it fail ⇒ that hop is dropping my data"
is a short, learnable rule, and teaching it is exactly what the distilled dataset is for.
The 0.5B answer also shows why the validator's target check is not optional: it tried to
blacklist itself, which is meaningless, and the local validator rejects it.

*(One wording fix for implementation: the measured prompt used `blacklist_neighbour`; the
codebase enum is `blacklist_neighbor`. Align before any run.)*

### Re-measured 2026-12-01 — the prompt got bigger, so the calls got slower

Raw output: `results/raw/local_call_timing_2026-12-01.json`. Harness:
`experiments/measure_local_calls.py` (committed this time, so the measurement is
repeatable — the 24.11 one was a scratch script and was not). Same machine, same frozen
decoding settings, same three-distinct-prompts rule, same three decision points
(n11/n12/n21 from S4 seeds 1–3).

**What changed:** the local prompt is now built programmatically from the section 4.2
field list, with the local system prompt written out in full — the cause table, the action
menu, the trust boundary, the answer format. That prompt is **1 078 tokens**, not 788.

| model | prompt tokens | **wall per call** | range | prompt eval | generate | out | ms per prompt token |
|---|---|---|---|---|---|---|---|
| Qwen2.5 **0.5B** | 1 078 | **11.3 s** | 11.1–12.7 | 7.5 s (66 %) | 1.5 s | 58 | 10.5 |
| Qwen2.5 **1.5B** | 1 078 | **16.8 s** | 16.2–20.0 | 13.0 s (77 %) | 2.2 s | 42 | 15.6 |
| **3B** (`mesh-qwen3b:v1`) | 1 078 | **32.1 s** | 30.6–35.6 | 25.2 s (78 %) | 4.4 s | 53 | 29.7 |

**The two measurements agree.** Per prompt token the laptop is doing 10.5 / 15.6 /
29.7 ms against 24.11's 11.9 / 17.4 / 31.5 ms — marginally *faster*, well inside the
run-to-run spread. The wall-clock rise of 20–29 % is explained by the prompt being 37 %
larger, and nothing else. Prompt evaluation is **66–78 %** of every call, which confirms
the section-7 finding rather than revising it: **on this hardware, cost is prompt size.**

**Consequence, and it is a real one.** The schedule numbers in sections 8 and 11 use
**32.1 s** for a 3B local call, not 24.8 s, which moves batch B1 from 16.5 h to **21.3 h**.
That is still one overnight run, so it changes no decision — but it is 4.8 h that was not
in the plan, and it was bought with a more complete prompt. **Trimming the system prompt
is the cheapest available speed-up**: it is almost pure prompt-evaluation time, and every
100 tokens removed is worth about 3 s per 3B call, or roughly 1 h 50 m across B1.

### A second spot check, and it replicates the first

The same three models, the same node n11 blackhole view — next hop `n10` advertising
`my_tq_to_them` 1.0 while `my_probes` deliver **0 of 5** — on the new prompt:

| model | answer |
|---|---|
| 0.5B | `cause: failure`, `set_ogm_interval` on **n11 — itself**, reason: "my_tq_to_them decays towards 0" |
| 1.5B | `cause: healthy`, `no_action`, reason: "my probes through n10 deliver some packets and not most" |
| 3B | `cause: interference`, `set_ogm_interval` on **n11 — itself** |

**None of the three named `blackhole`, and none blacklisted n10.** On 24.11, with a
differently-worded prompt, all three said `interference`. Two independent phrasings, six
calls, and the correct answer has not appeared once. It is still a spot check — 3 calls on
1 view — and no hypothesis is judged on it. But it no longer looks like a wording artefact,
and three things follow.

1. **Two of the three answers are not reasoning failures, they are rubric parroting.** The
   0.5B quoted the prompt's own description of `failure` ("my_tq_to_them decays towards 0")
   as its evidence, in a view where that value is **1.0**. The 1.5B quoted the prompt's
   description of `grayhole` ("deliver some packets and not most") as the reason for
   answering `healthy`, in a view where **nothing** was delivered. The models are matching
   the shape of the explanation rather than reading the numbers.
2. **H5a should be expected to be refuted, and the paper should be ready for that.** The
   3B is the model H5 runs on, and it still misses the easiest instance of the thing H5
   exists to measure. Plan section 9 already says this outcome is a result and gets the
   same prominence as H3's refutation; that is now the likelier branch, not the hedge. The
   local view **contains** everything needed — perfect TQ, zero delivery, one next hop —
   so a refutation would say the limit is the model, not the architecture.
3. **It is the strongest available argument for section 6 and for H7.** "My TQ to my next
   hop is perfect **and** my own probes through it fail ⇒ that hop is dropping my data" is
   one short, learnable rule. Six calls now say no untuned small model applies it. Teaching
   it is exactly what the distilled dataset is for, which makes H7 the part of this phase
   most likely to produce a positive result.

**One implementation requirement this exposed.** The 0.5B wrapped its JSON in a
```` ```json ```` fence; the other two did not. The existing `_extract_json` in
`src/agents/llm_client.py` takes the outermost balanced `{...}` and is therefore already
fence-tolerant — but the local arm must **reuse that same parser** rather than write a
second one. If one arm strips fences and another does not, H6a would measure fencing habits
instead of capability. Recorded in A11 as a requirement.

---

## 8. Runtime on this laptop, and a schedule that finishes before 09.12

### 8.1 The cost model, from measured numbers only

Two measured inputs, no guesses:

- **5.5 nodes wake per round** (section 4.1, from 359 real decision points).
- **6.2 rounds per run** — the centralised arm's recorded `decision_points`, 351 over
  57 runs. The decentralised arm uses the same loop and the same cadence.

So **34.1 local calls per run**. Multiplied by the per-call times of section 7:

| model | s per call | min per run | 70 runs (7 scen × 10 seeds) | 15 runs (3 scen × 5 seeds) |
|---|---|---|---|---|
| 3B | 32.1 | **18.2** | **21.3 h** | 4.6 h |
| 1.5B | 16.8 | 9.5 | 11.1 h | **2.4 h** |
| 0.5B | 11.3 | 6.4 | 7.5 h | **1.6 h** |

*(Revised 01.12 for the re-measured per-call times. The 24.11 version of this table used
24.8 / 13.7 / 9.4 s and read 14.1 / 7.8 / 5.3 min per run and 16.5 / 9.1 / 6.2 h for 70
runs. The call count per run is unchanged.)*

Simulation time itself is negligible: in the centralised batch, total wall clock
(57.7 h) divided by total calls (2 557) is 81 s, which is the per-call time — the
simulator costs nothing next to the model.

**One caveat on all of these.** 34.1 calls per run is an estimate built from the
*centralised* arm's wake pattern and round count. The decentralised arm has never run, so
the first real pilot (section 11) is also the first check on this number, and it is the one
input that could move the whole schedule. If the local arm wakes more nodes per round than
the centralised telemetry predicted, B1 grows in proportion.

### 8.2 The batches

*Revised 01.12: per-call times from the section 7 re-measurement, B3's run count
corrected from 280 to 140, and three batches added for H7 and the exploratory curve.*

| # | batch | runs | compute | where |
|---|---|---|---|---|
| B1 | **H5 primary** — `agents_local` at **3B**, S1–S6 + N0 × seeds 1–10 | 70 | **21.3 h** | laptop |
| B2 | **H6** — `agents_local` at 1.5B and 0.5B, S2/S4/S6 × seeds 1–5 | 30 | **4.0 h** | laptop |
| B3 | **dataset generation** — simulator only, no LLM, seeds 11–30 | 140 | **< 1 h** | laptop |
| B4 | **teacher rationales** (optional) — budget-capped, see 8.3 | — | **4 h** | laptop |
| B5 | **LoRA fine-tune, 0.5B** — section 10 | — | **≈ 1.5 h** | hosted T4 |
| B6 | **H7 eval** — tuned 0.5B, S2/S4/S6 × seeds 1–5 | 15 | **1.6 h** | laptop |
| B7 | exploratory data-size curve — 2 extra tunes (200, 1 000) + their runs | 30 | 3.2 h + 1 h | both |
| B8 | D-gossip arm (first thing cut) | 70 | 21.3 h | laptop |
| | **B1–B6 total (the committed scope)** | **255** | **≈ 32 h** | |

**H6's 3B cell costs nothing extra**: S2/S4/S6 × seeds 1–5 are already inside B1, so the
3B arm of the model-size comparison is read out of the primary batch rather than re-run.
**H7's untuned arm costs nothing extra** for the same reason: it is B2's 0.5B arm.

**The binding constraint is build days, not compute.** 32 hours of compute spread across
four or five overnight runs is comfortable — the opposite of the centralised phase, where
57.7 h of compute drove everything. What has to be watched is the coding days, and five of
them have already been lost (see the 01.12 update at the top).

### 8.3 The teacher budget, costed rather than assumed

A teacher pass is one call per example. At the 3B's measured 24.8 s for a local prompt, a
**4-hour budget buys about 580 attempts**; after filtering to teacher answers that match
the oracle, fewer survive, and the keep rate is itself reported. A 7B teacher is roughly
2.3× slower on this CPU — about 250 attempts in the same 4 hours — which is too thin.

**Recommendation: use the 3B as the teacher, on a stratified sample of ~580 of the
non-`healthy` examples.** Ship the rest of the dataset without rationales. The core
dataset — observation → cause → action — needs **no LLM at all** and is the certain
deliverable; rationales are the stretch on top of it. If B4 does not happen, the dataset
is still complete and still publishable.

### 8.4 The schedule — **SUPERSEDED, kept as the record**

> **Dead as of 01.12.** None of the build days below happened. It is left here unedited
> because it is the estimate the phase was planned on, and comparing it against what
> actually occurred is the honest version of the record. **The live schedule is section
> 11.**

Today is **Mon 24.11**. The deadline is **before Tue 09.12**. Two days are already
committed: 25.11 methodology in-class, 02.12 preliminary results in-class.

| date | work | compute overnight |
|---|---|---|
| **Mon 24.11** | Part 1 secured and committed. This plan written. **Decision point: approve or change it.** | — |
| **Tue 25.11** | **Methodology in-class.** No build. | — |
| **Wed 26.11** | **Freeze H5/H6 into preregistration §9 — before any run exists.** Build: local observation builder + local agent and prompt, with tests. | — |
| **Thu 27.11** | Build: local validator (6 checks + local twin) and local blacklist routing semantics. *The riskiest day — see 8.5.* | — |
| **Fri 28.11** | Build: runner arm and registry wiring. Pilot on the **mock** backend, 2 scenarios × 3 seeds. Fix what it finds. | — |
| **Sat 29.11** | Real-model pilot (3 runs, ~45 min). If it passes, **launch B1**. | **B1, 16.5 h** |
| **Sun 30.11** | B1 lands mid-morning. Run analysis and figures. Read the H5 verdict. | **B2, 3.2 h** |
| **Mon 01.12** | Write up preliminary results. H5 verdict and H6 descriptives both in hand. | — |
| **Tue 02.12** | **Preliminary results in-class.** | — |
| **Wed 03.12** | Dataset: oracle + unit tests first, then the generator. | **B3, < 1 h** |
| **Thu 04.12** | Generate, deduplicate, balance, write the datasheet. | **B4 teacher, 4 h** |
| **Fri 05.12** | Filter teacher answers against the oracle, report the keep rate, freeze dataset v1. | — |
| **Sat 06.12** | Buffer. D-gossip (B5) **only** if everything above is finished. | (B5 if free) |
| **Sun 07.12** | Buffer: re-runs, figures, threats-to-validity update. | — |
| **Mon 08.12** | Final figures and slides. **Everything complete.** | — |
| **Tue 09.12** | **Results in-class.** | — |

Four slack days (06.12–08.12 plus 01.12 evening) against six build days. The schedule
survives one bad day, not three.

### 8.5 The one item that can sink this, and its fallback

**Local blacklist semantics in the routing layer (Thu 27.11).** Everything else is new
code in new files; this one changes `src/meshsim/` — the simulator that produced the
committed results. A bug there is not a delay, it is a correctness problem for the whole
comparison.

Three rules for it:

1. It goes in as a **per-node filter at route selection** — node *i* skips next hops in
   its own local blacklist — and not as a change to TQ, OGM handling or the link model.
   The smallest possible surface.
2. The existing 346 tests must still pass **unchanged**. If a test needs editing to go
   green, that is a signal the change is bigger than intended, and it stops.
3. A regression check: re-run three committed centralised runs and confirm the rows are
   **byte-identical** to the ones in `results/raw/`. The baseline arm must not move,
   because the paper compares against it.

If it is not working by the end of **Fri 28.11**, the fallback is to run the D-local arm
with blacklisting implemented *above* the routing layer — node *i* drops its own data
destined via a blacklisted hop — which is measurably different and weaker, and would be
reported as such. That decision gets made on 28.11, not later.

---

## 9. What would make me stop, and say so

Written now, so it is not decided in the moment:

- **If the local agents also fail to blacklist the attacker** (H5a refuted), that is a
  result and it goes in the paper with the same prominence as H3's refutation. It would
  say the failure is the model, not the global view — which is genuinely useful, because
  it is the opposite of what section 2 predicts.
- **If 0.5B cannot produce schema-valid output often enough to run at all**, H6a is
  answered in the strongest possible way and the model-size sweep stops at 1.5B. Report
  the valid-answer rate and move on.
- **If the decentralised runs do not fit the schedule**, the matrix shrinks by *seeds*
  first, then by *scenarios*, never by dropping an arm — a missing seed weakens a test,
  a missing arm removes a comparison. Any shrink is recorded as an amendment with its
  date and reason **before** the affected runs happen.
- **If the local validator lets the mesh partition**, that is reported as a cost of
  decentralisation, not quietly patched after seeing it happen.

---

## 10. Hardware: what this laptop can and cannot do (measured 2026-12-01)

### 10.1 What is in the machine

| | |
|---|---|
| CPU | 12th Gen Intel Core **i5-1235U**, 10 cores / 12 logical (2 performance + 8 efficiency) |
| RAM | **15.7 GB**, of which **2.1 GB** was free when measured |
| GPU | **Intel Iris Xe Graphics** (integrated). `nvidia-smi` not found — **there is no NVIDIA GPU and no CUDA** |
| Disk | C: 175 GB, **0.94 GB free**. D: 115 GB free, E: 143 GB free |
| Ollama | 0.40.19, with `qwen2.5:0.5b`, `qwen2.5:1.5b`, `qwen2.5:3b`, `mesh-qwen3b:v1` — all **Q4_K_M** |
| ML stack | **none**: no torch, transformers, peft, trl, datasets, accelerate or bitsandbytes in `.venv` |

### 10.2 Can LoRA fine-tuning of 0.5B and 1.5B run locally? **No.**

Three independent reasons, each sufficient on its own.

**1. No CUDA device.** The ordinary LoRA stack (PyTorch + PEFT, and `bitsandbytes` for any
quantised variant) needs CUDA. `bitsandbytes` has no usable Intel-iGPU backend. The
nominal alternative, `intel-extension-for-pytorch` with an XPU device, targets Arc and
data-centre GPUs; Iris Xe is a Gen12 integrated part with no dedicated VRAM — Windows
reports 1 GB and the rest is borrowed system memory — and it is not a supported training
target. Treating this as a path would burn days before failing.

**2. CPU training is too slow by one to two orders of magnitude.** This is arithmetic from
our own measurements, not a guess. Section 7 measured prompt evaluation — which is a
forward pass — at **10.5 ms per token for 0.5B** and **15.6 ms for 1.5B**. A training step
is a forward plus a backward pass, and backward costs about twice forward, so a step is
roughly **3x a forward pass**:

| model | forward (measured) | training ~ fwd/3 | 1 epoch over 4 000 x 1 024-token examples | 3 epochs |
|---|---|---|---|---|
| 0.5B | 95 tok/s | ~32 tok/s | **36 h** | **~4.5 days** |
| 1.5B | 64 tok/s | ~21 tok/s | **54 h** | **~6.8 days** |

There is no AMX acceleration to rescue this: AMX is Sapphire Rapids and later server
silicon, and AVX-512 is fused off on 12th-gen consumer parts. Even halving these figures
with a shorter sequence length leaves 3 epochs of 0.5B at a day and a half of continuous
compute on the same machine that has to run the 32 h of evaluation batches.

**3. Not enough free disk to install the stack.** A CUDA-less torch plus transformers,
peft, trl, datasets and accelerate is roughly **2.5-3 GB** installed. **0.94 GB is free on
C:.** The base-weight download (0.5B fp16 ~ 1 GB, 1.5B ~ 3 GB) does not fit either.

### 10.3 Recommendation: Google Colab free tier

**Use a hosted T4.** A Colab free session gives a **Tesla T4 with 16 GB VRAM**, which is
far more than this job needs, and the job is small enough to finish inside one session.

| | 0.5B LoRA | 1.5B LoRA |
|---|---|---|
| base weights, fp16 | 1.0 GB | 3.1 GB |
| LoRA adapters (r=16, attn+MLP) | ~9 M params, 18 MB | ~18 M params, 36 MB |
| peak VRAM, batch 1 x 1 024 tok, grad ckpt on | **~4 GB** | **~8 GB** |
| 3 epochs over ~4 000 examples | **~40-60 min** | **~2-3 h** |
| fits a free T4 (16 GB) | comfortably | comfortably |

The T4 estimate comes from FLOP counting against a conservative achieved throughput. Three
epochs over 4 000 examples of 1 024 tokens is **12.3 M tokens processed**. A LoRA step
still pushes forward and backward through the whole network, so the cost is between 4N and
6N FLOPs per token — 6N for a full step, nearer 4N for LoRA, because the frozen layers need
input gradients but not weight gradients:

| model | 4N (LoRA) | 6N (upper bound) | at ~10 TFLOP/s achieved |
|---|---|---|---|
| 0.5B | 2.4e16 | 3.6e16 | **40 min - 1 h** |
| 1.5B | 7.4e16 | 1.1e17 | **2 h - 3 h** |

Against the CPU's 107 h for the same 0.5B job, that is a **~100x speed-up — two orders of
magnitude — and it is free.** Both model sizes are therefore in reach, not only the 0.5B,
and each fits inside a single free session.

Two practical points:

- **T4 is Turing, so use fp16, not bf16.** bf16 needs Ampere or later. If the session
  happens to allocate an L4 or A100, bf16 becomes available and is slightly more stable,
  so the notebook should pick its dtype from the device rather than hard-coding it.
- Checkpoint the adapter to Drive every epoch. Free sessions are pre-emptible, and a lost
  session should cost one epoch, not the run.

### 10.4 The round trip, and the two things that must not be got wrong

```
laptop                              Colab T4                        laptop
------                              --------                        ------
B3: oracle + generator
  -> dataset.jsonl (seeds 11-30)  ->  LoRA fine-tune (fp16)
                                      merge adapter into base
                                      convert to GGUF, quantise Q4_K_M
                                        -> mesh-qwen05b-tuned.gguf  ->  ollama create
                                                                        B6: H7 eval
```

1. **Quantise the export to Q4_K_M.** Every model already in use is Q4_K_M. If the tuned
   model were served at fp16 or Q8, H7 would be comparing a tuning effect against a
   quantisation effect and could not be interpreted. This is written into A11 as a
   condition of the hypothesis, not left to the notebook.
2. **Serve it through the same path with the same settings** — a Modelfile exactly like the
   committed one (`num_ctx` 8192, `temperature` 0, `seed` 42), same Ollama, same machine.

**Only the dataset leaves the machine, and it is simulator output.** No personal data, no
API keys, nothing from `.env`. Worth one sentence in the paper's reproducibility note,
because it is the only step in the whole project that is not local.

### 10.5 The disk blocker, and its fix

**0.94 GB free on C: blocks this phase** before any of the above. It is not only the ML
stack: Ollama's model store is already 3.09 GB under `%USERPROFILE%\.ollama`, the tuned
GGUF needs ~0.4 GB (0.5B) or ~1 GB (1.5B), and B1 will write run logs and prompt logs —
the centralised phase's `logs/` is 96 MB for 413 runs. Windows itself also needs headroom
for its page file; under 1 GB free it will start to swap badly, and the section 7 timings
were measured in that state.

**The fix is cheap: D: has 115 GB free and E: has 143 GB.**

1. Set `OLLAMA_MODELS` to a directory on D: and move the existing store there — recovers
   **3.09 GB** on C: immediately.
2. Point the fine-tuned GGUF download and any new large artefact at D:.
3. Keep the repository where it is; at 0.54 GB it is not the problem.

**This is the first task of the build order, because every later step assumes it.** It also
means the section 7 timings should be re-checked once the machine is not swapping — they may
improve, and they are the input to every estimate in section 8.

> **Done 2026-12-01.** `OLLAMA_MODELS` is set to `D:\ollama\models` as a user environment
> variable, the 3.09 GB store was copied there with robocopy (26 files, 0 failures), and the
> `C:` copy was deleted only after all four models were confirmed to load from `D:`.
> **C: free space went from 0.94 GB to 5.43 GB.**
>
> Verified rather than assumed: a fixed prompt was run against all four models before the
> move and again afterwards with the `C:` store deleted, and all four answers were
> byte-identical in text and token counts. Harness: `experiments/verify_models.py`.
>
> One wrinkle worth recording, because it will bite again: a process started from a shell
> that was itself started *before* the variable was set does not inherit it, and Ollama then
> falls back to the default `C:` path and reports an empty model list. The user-level
> variable is persistent and correct after a fresh login; until then, set
> `OLLAMA_MODELS` in the shell that launches Ollama. This is also a line the README now
> carries, because a reproduction attempt would hit it.

> **Still to re-check:** the section 7 timings were measured while `C:` had under 1 GB free
> and the machine was swapping. They have **not** been re-measured since. If they improve,
> every estimate in sections 8 and 11 improves with them; the schedule does not depend on
> that, so it is not a blocker.

---

## 11. The live build order, from 2026-12-01

Replaces section 8.4. **Today is Mon 01.12.** Fixed dates: **Tue 02.12 preliminary results
in-class**, **Tue 09.12 results in-class**, **16.12 figures**, **15.02 final paper**.

**The position to be honest about:** the decentralised arm will not exist for 02.12. The
preliminary-results presentation is therefore the centralised results — H1-H4, all four
verdicts, already finished, analysed and committed — plus this plan as the stated next
step. That is a legitimate preliminary-results talk and it needs no new work. **Nothing
below is required for 02.12.** The target for the decentralised work is **09.12**, and the
fine-tuning lands between 09.12 and 16.12.

### 11.1 Order of work, with dependencies

| # | step | depends on | build | compute |
|---|---|---|---|---|
| **0** | ~~**Free up C:** move `OLLAMA_MODELS` to D:, verify Ollama still serves all four models~~ — **DONE 01.12**, C: 0.94 -> 5.43 GB | — | — | — |
| **1** | ~~**Freeze A11** into `docs/preregistration.md` section 9 and commit~~ — **DONE 01.12**, before any decentralised run existed | review of A11 | — | — |
| **2** | ~~**Local observation builder** — node *i*'s view from node *i*'s state, section 4.2 fields only, with tests that assert nothing two hops away can leak in~~ — **DONE 01.12**, locality rule asserted for every node of a 16-node snapshot | 1 | 1/2 day | — |
| **3** | ~~**Local agent + prompt** — one call, cause + action, reusing `parse_json_object` from `llm_client.py` (section 7's fence note)~~ — **DONE 01.12**, prompt trimmed, parser reused | 2 | 1/2 day | — |
| **4** | ~~**Local validator** — the 6 checks of section 4.5 + the local twin replay~~ — **DONE 01.12**, six checks, unit-tested | 2 | 1/2 day | — |
| **5** | ~~**Local blacklist routing semantics** — *the risky step, section 8.5.* Per-node filter at route selection only. The 346 tests pass **unchanged**; three committed centralised runs reproduce **byte-identically**. **This is where the deferred 28.11 decision gets made**~~ — **DONE 01.12**, 346 tests unchanged, 3 committed runs byte-identical | 4 | 1 day | — |
| **6** | **Runner arm + registry wiring**, then **mock pilot** 2 scen x 3 seeds; fix what it finds | 3, 5 | 1/2 day | minutes |
| **7** | **Real-model pilot**, 3 runs at 3B. Also the first real check on the 34.1-calls-per-run estimate | 6 | 1/2 day | ~1 h |
| **8** | **B1 — H5 primary**, 70 runs at 3B | 7 | — | **21.3 h** |
| **9** | **B2 — H6**, 30 runs at 1.5B and 0.5B | 7 | — | **4.0 h** |
| **10** | ~~**Per-node oracle + its unit tests** — *prerequisite for H6d-f and H7, see A11.3.* Deterministic Python, tests before a single example is generated~~ — **DONE 01.12**, 16 tests, moved earlier as A11.3 requires | 2 | 1/2 day | — |
| **11** | **Analysis + figures** for H5 and H6; read the verdicts | 8, 9, 10 | 1/2 day | — |
| **12** | **B3 — dataset generation**, 140 runs, simulator only | 10 | 1/2 day | < 1 h |
| **13** | Deduplicate, balance, **datasheet**; freeze dataset v1 | 12 | 1/2 day | — |
| **14** | **B4 — teacher rationales** (optional), filter against the oracle, report the keep rate | 13 | 1/4 day | 4 h |
| **15** | **B5 — LoRA fine-tune on Colab**, export merged GGUF at **Q4_K_M**, `ollama create` | 13 | 1/2 day | ~1.5 h hosted |
| **16** | **B6 — H7 eval**, 15 runs with the tuned 0.5B | 15 | — | **1.6 h** |
| **17** | **B7 — data-size curve** (exploratory): 2 further tunes + 30 runs | 15 | 1/4 day | 3.2 h + 1 h |
| **18** | **B8 — D-gossip** (exploratory, first to be cut) | 5 | 1 day | 21.3 h |

**~7 build days and ~32 h of compute for steps 0-16**, the committed scope. Steps 17 and
18 are exploratory and are cut first, in that order.

### 11.2 Dates

| date | work | compute overnight |
|---|---|---|
| **Mon 01.12** | **Done:** step 0 (C: freed, Ollama store on D:), step 1 (A11 frozen), prompt logs committed, 02.12 upload prepared. | — |
| **Tue 02.12** | **Preliminary results in-class** — the centralised H1-H4. No build. | — |
| **Wed 03.12** | Steps 2-3: observation builder, local agent (step 1 done early) | — |
| **Thu 04.12** | Steps 4-5: local validator, **local blacklist routing** (the risky one) | — |
| **Fri 05.12** | Steps 6-7: runner wiring, mock pilot, real pilot. **If the pilot passes, launch B1.** | **B1, 21.3 h** |
| **Sat 06.12** | B1 lands late morning. Step 10: the oracle + its tests. Launch B2. | **B2, 4.0 h** |
| **Sun 07.12** | Step 11: analysis and figures. **Read the H5 and H6 verdicts.** | — |
| **Mon 08.12** | Slides and figures for 09.12. | — |
| **Tue 09.12** | **Results in-class — H5 and H6 in hand.** | — |
| **Wed 10.12** | Steps 12-13: dataset generation, datasheet, freeze v1 | **B4 teacher, 4 h** |
| **Thu 11.12** | Step 15: fine-tune on Colab, export, `ollama create` | **B6 H7 eval, 1.6 h** |
| **Fri 12.12** | Step 16 analysis: **the H7 verdict.** | — |
| **Sat 13.12** | Buffer. Step 17 (data-size curve) only if everything above is done. | (B7 if free) |
| **Sun 14.12** | Buffer: re-runs, threats-to-validity update. | — |
| **Mon 15.12** | Final figures. | — |
| **Tue 16.12** | **Figures due. Everything complete.** | — |

**Slack: four days** (13.12-15.12, plus 08.12) against seven build days. The two
immovable constraints are B1 finishing before 09.12 — it must launch on **05.12** at the
latest — and step 5 not overrunning, because steps 6 onward all queue behind it.

### 11.3 What slips first, if it has to

In this order, and the reason is always that a missing seed weakens a test while a missing
arm removes a comparison (A11.6):

1. **B8 D-gossip** — already exploratory; D-local alone answers H5.
2. **B7 data-size curve** — exploratory.
3. **B4 teacher rationales** — the dataset is complete and publishable without prose.
4. **H7 / the fine-tune** — the dataset remains a contribution on its own.
5. **B2 seeds**, 5 -> 3, before dropping any model arm from H6.
6. **B1 seeds**, 10 -> 7, last of all, and recorded as a further amendment *before* the
   affected runs.

**Never cut:** B1's scenario coverage, the oracle's tests, or the byte-identical
regression check in step 5.
