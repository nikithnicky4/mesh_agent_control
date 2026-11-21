# Study guide — from zero to the paper

Written to be read **in order**, from knowing nothing to defending the result. Every
term is explained the first time it appears. `docs/learning-log.md` is the deeper,
day-by-day record; this file is the ramp up to it.

How to use it: read a part, close the file, and write the "say it in one breath" box
from memory on paper. That is the exam.

---

## Part 0 — The whole project in one breath

A **mesh network** is a group of radios that relay for each other. The settings that
control them are normally fixed once and never touched. When something goes wrong — a
node dies, the air gets noisy, someone walks away, or a node *lies* — those fixed
settings stay wrong.

We built a loop where **LLM agents diagnose what went wrong and change the settings**,
with a **deterministic safety check** that can veto them. We compare it against doing
nothing, against hand-written rules, and against the best fixed settings chosen with
hindsight.

> **Say it in one breath:** mesh settings are static, failures and attacks are not, so
> we put a diagnosing agent in the loop and a non-AI validator in front of the actuator.

---

## Part 1 — Networks, from scratch

**A network** is machines that can send each other messages. **Wireless** means the
message is radio, so anyone in range hears it and range is limited.

**Single-hop** is everyone talking to one access point (your home Wi-Fi). If the access
point dies, everything dies.

**Multi-hop / mesh**: if A cannot reach the gateway directly, it sends to B, and B
relays to the gateway. Every node is both an endpoint and a router.

- **Node** — one radio/computer in the mesh. Ours are named `n00`…`n33` on a 4×4 grid.
- **Link** — two nodes close enough to hear each other. In our simulator a link exists
  if the distance is below the radio range, which is set by transmit power.
- **Gateway** — the node everyone is trying to reach (our traffic destination).
- **Hop** — one relay step. A route of 3 hops passes through 2 relays.

**Why mesh at all?** No central point of failure, no cabling, nodes can be added
anywhere. That is why they are used for disaster response, sensor fields, village
networks, factories.

**Our concrete setup:** 16 nodes in a 4×4 grid, neighbours 240 m apart; a 300-second
run; a fault injected at t = 100 s; the first 10 s ignored as warm-up.

> **Examiner question (easy):** *"What makes a network a mesh?"*
> Every node forwards for every other node, so connectivity does not depend on one
> central device.

---

## Part 2 — Routing: how a packet finds its way

**Routing** = deciding which neighbour to hand a packet to next. Each node keeps a
**routing table**: "for destination G, my next hop is B".

Two classic families:
- **Link-state** — every node learns the whole map and computes shortest paths (OSPF).
- **Distance-vector** — every node only knows "how good is my route to G, via whom",
  learned from neighbours gossiping. Cheaper, and what mesh protocols use.

**batman-adv** (the protocol we imitate) is distance-vector-ish and has one neat idea:
instead of counting hops, it measures **how reliably packets actually arrive**.

### OGM and TQ — the two words you must own

- **OGM (Originator Message)** — a small "I am alive" broadcast. Every node sends one
  every **`ogm_interval`**, default **1.0 s** (the real batman-adv default). We allow
  0.5 s to 5 s.
- **TQ (Transmit Quality)** — the share of a neighbour's expected OGMs that actually
  arrived, over a sliding **10-second** window. TQ 1.0 = perfect link, 0.5 = half lost.

A whole route's quality (**path TQ**) is the product of its links' TQ, times a penalty
per hop. batman-adv charges **15/255 ≈ 6 %** per hop, so a longer route is only chosen
if it is genuinely better. **The next hop is the neighbour with the best path TQ.**

**The trade-off to remember:** a *shorter* OGM interval means fresher TQ, so faults are
noticed sooner — but more control traffic. Control traffic is overhead; it is bytes that
carry no user data. That trade-off is exactly what a controller has to manage.

> **Examiner question (medium):** *"Why did you add the 15/255 hop penalty?"*
> Without it, the sampling noise in a TQ estimate (~3 % per link at a 0.5 s interval)
> was larger than the cost of a hop (~2 %), so the router reshuffled routes on noise
> alone and a long OGM interval looked free. It is the protocol's real published
> constant, not a number we tuned. Recorded as amendment A5.

---

## Part 3 — What goes wrong, and the two that are *attacks*

Four honest problems and two dishonest ones. Each becomes a **scenario** (S1–S6):

| | What happens | Our scenario |
|---|---|---|
| Node failure | A node switches off and sends nothing | **S1** |
| Interference | One area gets noisy; links there lose packets | **S2** |
| Mobility | A node moves out of range of its neighbour | **S3** |
| **Blackhole** | A malicious node forwards OGMs normally but **drops every data packet** | **S4** |
| **Grayhole** | Same, but drops only *some* (30–50 %) — harder to spot | **S5** |
| Both at once | Interference **and** a grayhole together | **S6** |

### The single most important idea in the whole paper

There are two "planes":
- the **control plane** — the OGMs, the routing chatter;
- the **data plane** — the actual user packets.

A blackhole node is **honest on the control plane and dishonest on the data plane**. It
keeps sending OGMs, so its **TQ stays perfect**, so the routing metric *recommends* it —
and then it throws your data away. The metric is blind to it by construction.

**So how can we see it at all?** With a **probe**: a real data packet sent along the
current route, whose arrival we check. Probes are data-plane evidence. That is why the
telemetry tool `probe_path(src, dst, n)` exists.

> **Say it in one breath:** TQ measures the control plane, attacks happen on the data
> plane, so detecting them needs probes, not routing metrics.

> **Examiner question (hard):** *"Why is a grayhole harder than a blackhole?"*
> A blackhole makes delivery on that route go to zero, which is unambiguous. A grayhole
> drops a fraction, which looks exactly like a weak or noisy link — and under S6 there
> genuinely *is* a noisy link, so the evidence is ambiguous by design.

---

## Part 4 — Controllers: who decides, and the baselines

A **controller** watches the mesh and may change settings. Ours may choose only from a
fixed menu of **action types**: `set_ogm_interval`, `set_tx_power`, `set_channel`,
`blacklist_neighbor` (ban a node from all routes), `no_action`.

The six arms we compare:

| Arm | What it does | Why it is in the study |
|---|---|---|
| `fixed` | never changes anything | the floor: what happens today |
| `rules` | threshold if-then rules, tuned on **separate seeds** | the honest competitor |
| `best_static` | the best fixed settings per scenario, chosen with hindsight | a **ceiling**, not a competitor |
| `agents` | monitor + planner + validator (**ours**) | the thing being tested |
| `agents_no_validator` | identical, one Boolean flipped | isolates the safety layer (H4) |
| `single_agent` | one LLM does diagnosis *and* planning | isolates the two-agent split |

Two things examiners probe here:
- **`best_static` is not a competitor.** It is told the scenario in advance, which no
  real controller knows. It bounds how good any fixed configuration could be.
- **The rules were tuned with the same effort as our prompts, on seeds that are never
  measured.** Otherwise we would be comparing a tuned system to an untuned one.

---

## Part 5 — LLMs and agents, from scratch

**An LLM (large language model)** predicts the next piece of text. You give it a
**prompt** (text in), it returns **completion** (text out). It has no memory between
calls and no access to anything you do not put in the prompt.

- **Token** — roughly ¾ of a word; the unit models count in. Our prompts are ~3 300
  tokens, our answers ~50.
- **Temperature** — randomness. **0** means "always take the most likely next token",
  which is as deterministic as we can ask for. We use 0 everywhere.
- **Context window** — the maximum prompt it can read. Ours is set to **8192** tokens,
  because the default 4096 would silently cut off the start of our longest prompts.

**An agent** is an LLM placed in a loop with **tools** (functions it can call) and a
**goal**, so its text output causes actions in a system. Ours has three telemetry tools:
`get_link_stats`, `get_neighbors`, `probe_path`.

### Our two agents, and why they are two

1. **Monitor** — reads telemetry, outputs a **diagnosis**: affected nodes, most likely
   cause, evidence. It has **no action menu at all**, so the only thing it can be judged
   on is whether the *cause* is right.
2. **Planner** — reads the diagnosis, picks an **action type**. It does **not** pick
   numbers; bounded rules in code pick every value.

**Why split the number-picking out?** Related work (LLMNet) found LLMs weak at numeric
tuning but reasonable at classification. So we let the model do the part it is good at
(what *kind* of problem is this) and let code do the part it is bad at (what exact
value).

**Why event-triggered?** A cheap non-LLM anomaly check (has PDR or loss deviated?) wakes
the agents. Otherwise we would pay for a model call every second. Each run is capped at
**12 agent invocations** — the same cap for every arm, so no arm gets more chances.

> **Examiner question (medium):** *"Your telemetry comes from the network. One of those
> nodes may be the attacker. Is that not dangerous?"*
> Yes, and it is treated as **untrusted data**. A malicious node can put text into
> fields we show the model, which is a prompt-injection channel — that is scenario S7.
> The structural defence is that the model's output is not executed directly: it names
> an action type, code supplies the values, and the validator can veto the result.

---

## Part 6 — The validator: why the safety layer is *not* an LLM

The **validator** is plain Python. No model. Given a proposed plan it checks properties
and either approves or rejects with a reason. A rejected plan goes back to the planner
once, with that reason.

What it checks:
1. the mesh stays **connected** (no node is cut off from the gateway);
2. no node becomes **isolated**;
3. control **overhead** stays within budget;
4. **at most 2 changes** per round;
5. a **digital twin** replay — a deep copy of the simulator, run forward 20 s, to see
   what the plan would actually do.

Two subtleties worth marks:

**(a) It compares, it does not assert (amendment A6).** The four state properties are
checked as *differences* against doing nothing, not as absolutes. Why: once a node has
physically driven out of range, the mesh is already broken, and an absolute rule like
"the mesh must be connected" would blame every plan for a fault no plan caused. A safety
layer that forbids everything is not safe, it is inert.

**(b) It cannot prevent a false accusation (threat K7).** Blacklisting an *honest* node
that nobody routes through breaks none of its structural properties, so it is approved.
We measured this happening. The claim must therefore be **"it blocks plans that would
damage the mesh"** — never "it prevents false accusations".

> **Say it in one breath:** the decision may be probabilistic, but the thing that
> touches the network is deterministic and auditable.

---

## Part 7 — Measuring: the metrics, defined before the data

Every definition was fixed in `docs/preregistration.md` *before* any run, so no
definition could be chosen after seeing results.

- **PDR (Packet Delivery Ratio)** — delivered ÷ sent data packets. The headline.
- **Recovery time** — from the fault until PDR is back to **95 % of its pre-fault value
  and stays there for two consecutive 5-second buckets**. If it never does, the run is
  **censored** at 200 s and counted separately.
  *Why "and stays there"?* Because PDR bounces; one good bucket is luck, not recovery.
- **Diagnosis accuracy** — share of diagnoses matching the scenario's true cause. A run
  with a fault but **no** diagnosis scores 0 — failing to diagnose is not neutral.
- **Time to isolate** — fault → an *applied* action blacklists the true attacker.
- **False accusations** — applied blacklists naming an honest node.
- **Unsafe changes applied** — applied actions violating ≥1 validator property. The
  validator runs in **shadow mode** for every arm (it always evaluates and records, but
  only *blocks* for `agents`), because otherwise H4 could not be measured at all.
- **Control overhead** — total OGM bytes.
- **LLM cost** — calls, tokens, decision latency.

**Simulated time is paused while the agents think**, so a slow model can never look like
a worse controller. Real latency is logged separately.

---

## Part 8 — Statistics, from scratch

**Why statistics at all?** Each run uses a random **seed**, so results differ run to run.
With 10 runs per cell we must show a difference is not just luck.

**Median, not mean.** The median is the middle value. We use it because recovery time is
**skewed** (a few huge values) and **censored** (many runs tied at exactly 200 s). A mean
is dragged around by both. We report median + range + **IQR** (the spread of the middle
half).

**The test: Mann–Whitney U.** Plain words: pool all 20 numbers, rank them smallest to
largest, and ask whether one group's ranks sit systematically higher than the other's.
- It is **non-parametric** — it assumes nothing about the shape of the distribution.
  A t-test assumes roughly normal data; ours is not.
- It handles **ties**, which censoring creates in bulk.
- **Two-sided** — we test "different", not "better", which is the conservative choice.

**The p-value.** The probability of seeing a difference this large if there were really
no difference. **p < 0.05** is our threshold (**alpha**). p is *not* the probability the
hypothesis is true — that misreading is a classic examiner trap.

**The effect size: Vargha–Delaney A12.** p says "is there a difference"; A12 says **how
big**. A12 = the probability that a random run from group A beats a random run from
group B. 0.5 = no difference; 1.0 = A always wins. Thresholds: **0.56 small, 0.64
medium, 0.71 large**. We never report a p without an A12 beside it.

**Multiple comparisons and Holm.** Run 10 tests at alpha 0.05 and you expect about one
false positive by chance. **Holm** fixes this: sort the p-values, multiply the smallest
by 10, the next by 9, and so on. We apply it **within each hypothesis family** (H1: 1
test, H2: 10, H3: 2, H4: 2) and never pool across hypotheses.

**The power floor — know this number.** With 10 vs 10 runs, the smallest p the test can
*possibly* produce is about **1.1 × 10⁻⁵**, which clears even the strictest corrected
threshold. With 3 vs 3 it is **0.1** — above alpha, so at 3 seeds *nothing* can ever be
significant, however perfect the separation. Our pilot hit exactly that: A12 = 1.000
(perfect separation) and still "not supported". That is why there are 10 seeds.

> **Examiner question (hard):** *"You found A12 = 1.0 and still said 'not supported'.
> Explain."* Effect size and significance answer different questions. With n = 3 per
> group there are only 20 possible rank orderings, so even the most extreme one has
> probability 0.1 — the data cannot be surprising enough. The separation is real but the
> sample cannot rule out chance.

---

## Part 9 — Why the method is trusted: preregistration, controls, threats

**Preregistration** = writing down hypotheses, metrics, number of runs and analysis
*before* running, so you cannot invent a favourable rule afterwards. Ours is frozen with
**10 amendments**, each dated, each filed before the confirmatory runs, each saying what
changed and why. Knowing two or three amendments by name is worth marks:

- **A1** recovery must be *sustained*, not a single good bucket.
- **A5** the batman-adv hop penalty (see Part 2).
- **A6** the validator judges differences, not absolutes (Part 6).
- **A9/A10** how a family of comparisons combines into one verdict — written down while
  no results existed.

**The four hypotheses:**
- **H1** (diagnosis): on S6, `agents` name the cause right more often than `rules`.
- **H2** (recovery): across S1–S5, `agents` recover faster than `fixed` and `rules`.
- **H3** (security): `agents` isolate the attacker faster, **and** never accuse an
  honest node in the negative control.
- **H4** (safety): removing the validator raises unsafe changes and lowers PDR.

**The four control runs** — run *before* the main experiment; if one fails, stop:
- **A/A**: `fixed` vs `fixed` on different seeds → there must be **no** difference. A
  significant A/A result means the pipeline or the seeding is broken. (Ours: p = 0.762.)
- **Positive**: a blackhole dropping 100 % on the only path → both `rules` and `agents`
  **must** detect it. Proves the detection pipeline can see what it must see.
- **Negative**: no fault at all → the agents must change nothing harmful and accuse
  nobody.
- **Perturbation**: other topologies and run orders → conclusions unchanged.

**Threats to validity, the four types, one line each:**
- **Conclusion** (is the statistic sound?) — only 10 seeds, but the p-floor clears it.
- **Internal** (could something else cause it?) — rules tuned on separate seeds; every
  arm gets the same decision budget and the same machine.
- **Construct** (are we measuring what we claim?) — our TQ is a simplification of real
  batman-adv TQ; the validator cannot stop false accusations (K7).
- **External** (does it generalise?) — a simulation with no MAC layer; S1 and S3 wake a
  controller in only 2–3 runs out of 10 (A8), so a null result there says nothing; the
  model is small because the machine has no GPU (E6).

---

## Part 10 — The smoke test: a pipeline check, **not** a result

Read this part knowing what it is. A **smoke test** is one run whose job is to prove the
machinery works end to end — that answers parse, that the loop closes, that the timing
is what we budgeted. It is **n = 1**, it was not preregistered, and **nothing in it is
evidence for or against any hypothesis**. H1–H4 are judged only by the confirmatory
matrix, through `analyze.py`, under the rules frozen in the preregistration. Quoting a
smoke run as a finding would be exactly the error preregistration exists to prevent.

So: use these numbers to answer *"did your pipeline actually work with a real model?"*
and never to answer *"what did you find?"*

From the **real-model smoke test** (one S6 run, `mesh-qwen3b:v1`, 24 calls, 37 minutes):

1. **The model's answers parse** — 24/24, zero malformed.
2. **The monitor got the compound cause right** — it said `interference+grayhole`, 7 of
   9 diagnoses correct (0.78).
3. **The planner rewords but does not revise.** Told "9 changes requested, at most 2
   allowed; nodes would have no route to the gateway", it returned the *same nine
   actions* with a rephrased justification. Four out of four times.
4. **The validator blocked 6 plans and let 3 through; zero unsafe changes were applied.**
5. **It still recorded one false accusation and never isolated the real attacker** — K7,
   measured.

What these five points license you to say is narrow and worth saying precisely: *the
pipeline runs end to end against a real model, at the cost we budgeted, and the
measurement instruments work.* Nothing more. Whether the validator matters, whether the
agents diagnose better, and which hypothesis ends up strongest are questions the
confirmatory runs answer — and the answer stands whichever way it falls, including
"refuted".

> **Examiner question (hard):** *"Your smoke test already shows the validator blocking
> six plans. Is that not your result?"*
> No. It is one run, outside the preregistered design, with n = 1 and no comparison arm.
> H4 is a comparison of `agents` against `agents_no_validator` over 60 runs each with a
> Holm-corrected test and an effect size. A single run cannot support, weaken or refute
> it, and treating it as though it could would be choosing the conclusion before the
> data.

**Known-weak spots to own before being asked:**
- **H1's claim had to change.** The rules originally *could not say* `interference+
  grayhole`, so their S6 accuracy was 0.0 **by construction** — a rigged comparison. We
  added rule R4 (amendment A7) so they can. Their accuracy is now 0.02, not because the
  rule is bad but because permitting it cheaply produced 403 false accusations on the
  tuning seeds, so the no-accusation filter forces the threshold up. The defensible
  claim is **"the agents name the compound cause more often at the same false-accusation
  rate"**, and both numbers belong in the table.
- **S1 and S3 are weak scenarios** (A8) and 4 of H2's 10 comparisons live there.

---

## Glossary — one line each

| Term | Meaning |
|---|---|
| Mesh | network where every node relays for the others |
| Node / link / hop | a radio / a usable connection / one relay step |
| Gateway | the destination everyone routes to |
| OGM | "I'm alive" broadcast, default every 1.0 s |
| TQ | share of expected OGMs received, over 10 s |
| Path TQ | product of link TQs, minus 15/255 per hop |
| PDR | delivered ÷ sent data packets |
| Control plane / data plane | routing chatter / real user traffic |
| Probe | a real data packet used as evidence |
| Blackhole / grayhole | drops all / some data while routing honestly |
| Controller | the thing that changes settings |
| Validator | deterministic Python veto in front of the actuator |
| Digital twin | deep copy of the simulator, replayed forward to test a plan |
| Token / temperature / context | model text unit / randomness (0) / max prompt size (8192) |
| Seed | fixes the randomness so a run is repeatable |
| Censoring | recording "never happened" as the maximum value |
| Median / IQR | middle value / spread of the middle half |
| Mann–Whitney U | rank-based test for "are these two groups different" |
| A12 | probability a random run from A beats one from B |
| Holm | correction for running several tests at once |
| Preregistration | fixing hypotheses and analysis before seeing data |

---

## Ten questions to answer out loud, easy → hard

1. What is a mesh network, and why would anyone use one?
2. What is an OGM, and what is TQ?
3. Why does a shorter OGM interval have a cost?
4. Why can the routing metric not see a blackhole?
5. Why is a grayhole harder to detect than a blackhole?
6. Why does your planner not choose numeric values?
7. Why is the validator plain Python and not a second LLM?
8. Why median and Mann–Whitney U instead of mean and a t-test?
9. What does A12 = 1.0 with p = 0.1 mean, and why can both be true?
10. Your agent accused an honest node. Does that not destroy your safety claim?

*(Answer 10: no, but it bounds it. The safety claim is about **damage to the mesh** —
connectivity, isolation, overhead, change budget — and those were never violated. A
false accusation is a *correctness* failure of the diagnosis, which is why it is
measured as its own metric and reported as threat K7 rather than hidden inside the
safety claim.)*
