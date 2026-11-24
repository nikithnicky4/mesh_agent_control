# Plan: decentralised small agents, one per node

**Status: a plan. Nothing in this document has been built.** No file under `src/` has
been changed and the preregistration has not been amended. Section 5 is a *draft*
amendment, written to be reviewed and then frozen before any decentralised run exists.

Date: 2026-11-24. Author: Nikith. Written in response to supervisor feedback of the same
week.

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

---

## 8. Runtime on this laptop, and a schedule that finishes before 09.12

### 8.1 The cost model, from measured numbers only

Two measured inputs, no guesses:

- **5.5 nodes wake per round** (section 4.1, from 359 real decision points).
- **6.2 rounds per run** — the centralised arm's recorded `decision_points`, 351 over
  57 runs. The decentralised arm uses the same loop and the same cadence.

So **34.1 local calls per run**. Multiplied by the per-call times of section 7:

| model | min per run | 70 runs (7 scen × 10 seeds) | 15 runs (3 scen × 5 seeds) |
|---|---|---|---|
| 3B | 14.1 | **16.5 h** | 3.5 h |
| 1.5B | 7.8 | 9.1 h | **1.9 h** |
| 0.5B | 5.3 | 6.2 h | **1.3 h** |

Simulation time itself is negligible: in the centralised batch, total wall clock
(57.7 h) divided by total calls (2 557) is 81 s, which is the per-call time — the
simulator costs nothing next to the model.

### 8.2 The batches

| # | batch | runs | compute |
|---|---|---|---|
| B1 | **H5 primary** — `agents_local` at **3B**, S1–S6 + N0 × seeds 1–10 | 70 | **16.5 h** |
| B2 | **H6** — `agents_local` at 1.5B and 0.5B, S2/S4/S6 × seeds 1–5 | 30 | **3.2 h** |
| B3 | **dataset generation** — simulator only, no LLM, seeds 11–30 | 280 | **< 1 h** |
| B4 | **teacher rationales** (optional) — budget-capped, see 8.3 | — | **4 h** |
| B5 | D-gossip arm (first thing cut) | 70 | 16.5 h |
| | **B1–B4 total** | | **≈ 24 h** |

**H6's 3B cell costs nothing extra**: S2/S4/S6 × seeds 1–5 are already inside B1, so the
3B arm of the model-size comparison is read out of the primary batch rather than re-run.

**The binding constraint is build days, not compute.** 24 hours of compute across four
overnight runs is comfortable — the opposite of the centralised phase, where 57.7 h of
compute drove everything. What has to be watched now is the six days of coding.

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

### 8.4 The schedule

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
