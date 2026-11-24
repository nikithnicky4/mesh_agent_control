# Methodology notes

Raw material for the Methodology section of the paper. Written in **past tense**, recording
tools, parameters and settings as they are actually used. No results here - results come only
from `results/raw/`.

## Implementation environment

The experiment was implemented in Python (3.10+; developed on 3.14) on Windows 11. The mesh
topology was represented as a graph with **NetworkX**, and time was advanced by the
discrete-event framework **SimPy**, which allowed simulated time to be paused while the LLM
agents were queried. Figures were produced with **matplotlib** and result tables with
**pandas**. Library versions were pinned in `requirements.txt` so that runs remained
comparable across days.

## Repository and reproducibility

The code was organised so that each component of the control loop corresponded to one module:
telemetry tools, monitor agent, planner agent, validator and the simulator itself. Raw
per-run CSV files were written to `results/raw/` and were never overwritten or deleted; the
experiment runner skipped configurations whose CSV already existed, which made the run matrix
resumable across several days (relevant because the free LLM tiers used had daily request
caps). Every prompt and model response was appended to `logs/llm/*.jsonl`. API credentials
were read from environment variables only and the `.env` file was excluded from version
control.

## Mesh and link model

Nodes were placed on a 2D plane and described by a position, a transmit power, a Wi-Fi
channel and an operational state. A radio link was taken to exist between two live nodes
when they used the same channel and their distance was below the radio range implied by
their transmit power, where the range followed the log-distance path loss model with
exponent n = 3 and a reference of 100 m at 20 dBm. Where two nodes differed in transmit
power, the smaller of the two ranges was used, which made links symmetric by construction.
Each link carried a packet loss probability composed of a base loss and an additional loss
contributed by any circular interference zone covering either endpoint; a zone applied to a
single channel, or to all channels when a broadband emitter was modelled. A node that failed
stopped transmitting and was removed from the link graph entirely.

The link graph was treated as derived state and recomputed from the node configuration after
every change, so that a configuration change applied by a controller and a copy of the
network taken by the validator could never disagree about connectivity. The same deep copy
mechanism later served as the digital twin.

## Routing protocol

A simplified form of batman-adv was implemented. Every live node broadcast an
originator message (OGM) at its own interval, with a random initial offset so that
broadcasts were not synchronised. Each neighbour received a broadcast independently
according to the link loss probability. Link quality (TQ) was then measured locally
at each receiver as the number of OGMs actually received from a neighbour divided by
the number expected within a sliding time window of 10 s. A time-based window was
used rather than a count of the last N messages, so that a node which stopped
transmitting decayed out of its neighbours' tables instead of retaining its last
value indefinitely.

Routes were recomputed once per second. The path metric was the product of the per-hop
TQ values, with batman-adv's per-hop penalty charged once per forwarding, maximised by
minimising the sum of their negative logarithms, which allowed a single Dijkstra run
rooted at the gateway to produce every node's best path; because all routes were
prefixes of one shortest-path tree, hop-by-hop forwarding was loop-free by construction.
A constant factor per hop is a constant cost per edge in logarithmic space, so the
penalty was charged inside the same Dijkstra run, with one penalty returned afterwards
because a path of h hops is forwarded h-1 times.

The penalty used the protocol's own published default, 15 out of 255, and it was added
after an earlier version of the metric had been found to prefer the longest available
OGM interval in every scenario. The diagnosis was that nothing in the metric made a long
path worse than a short one except the product of the per-hop values, whose sampling
noise at a 0.5 s interval is about 3 % per link against the roughly 2 % of additional
loss that one further hop costs - and because that noise grows as the interval shortens,
paying for faster detection made routing worse and a long, cheap interval appeared
optimal. That inverts the trade-off the controllers exist to manage. With the penalty,
one additional hop costs a fixed 5.9 %, which is clear of the noise. The change was made
before any main run existed and both tuned baselines were re-fitted afterwards; it moved
the hindsight-optimal static configuration from a 5.0 s to a 0.5 s interval on three of
the six scenarios. The routing computation used only the measured TQ tables and not the
true link graph, so a failed node continued to be used as a next hop until its
receptions aged out of the window. The detection delay that this produces is the
mechanism by which the OGM interval trades reaction speed against control overhead.

## Traffic, attackers and measurement

Each non-gateway node sent one data packet per second to the gateway along its current
route. A packet was lost on a hop with the link's loss probability, and each
intermediate node decided whether to forward it: honest nodes always forwarded,
blackhole nodes never did, and grayhole nodes dropped a configured fraction. Attacker
behaviour applied to forwarded traffic only, never to a node's own packets, and was
confined to the data plane: attackers continued to broadcast OGMs normally, so their
TQ was unaffected. Every packet outcome was recorded with its cause of loss
(``no_route``, ``link_loss``, ``blackhole``, ``grayhole``), which provided the ground
truth against which a diagnosis was later scored.

Runs began with a 10 s warm-up during which OGMs flowed but no data was sent, so that
the TQ window could fill before measurement began. A single seeded pseudo-random
number generator supplied every random draw in a run -- OGM reception, link loss,
attacker drops and process offsets -- so that a run was reproducible from its seed
alone. Time was advanced by SimPy and was independent of wall-clock time.

## Scenarios

Each scenario bundled the topology, the events that injected the fault, and the ground
truth used for scoring: the cause label, the nodes switched off, and the identity of the
attacker. The ground truth was never passed to a controller or an agent; it was read only
when a diagnosis or an accusation was scored. All faults were injected at t = 100 s of a
300 s run, identically in every arm, so that fault timing could not confound a comparison.

S1 switched off a gateway neighbour (n01). Because the 4x4 grid is 2-connected, this did
not partition the mesh: delivery fell sharply for one measurement bucket, while routes
still pointed into the dead node, and returned once its OGMs aged out of the TQ window.
S2 introduced a circular interference zone of radius 100 m around n22 adding 0.4 loss on
channel 1; a 120 m radius was considered and rejected because the grid spans only 240 m, at
which point the "area" would have covered most of the network. S4 and S5 used the same
relay (n10, one of the two gateway neighbours) as a blackhole and as a grayhole dropping
40% respectively, so that the two attacks differ only in intensity. A negative control with
no injected fault was defined alongside them.

Measured without any controller, on one seed: S1 recovered in 5 s, S2 never recovered,
and the two attacks degraded delivery by 0.10 (grayhole) and 0.24 (blackhole) relative to a
pre-fault PDR of 0.911. S2 and S5 produced similar aggregate delivery ratios, confirming
that packet delivery alone does not separate interference from a grayhole, which is the
ambiguity scenario S6 is built on.

S3 moved one node. The node was chosen by role rather than by name - the gateway neighbour
through which the most other nodes routed - and it travelled radially outward from the
mesh's centre of mass, 29 m every 4 s for five steps: 145 m in 20 s, about 7 m/s, a vehicle
driving away. Both choices were forced by requirements rather than preferred. Candidates
were compared over ten seeds, and an interior node or a quarter-relay moved delivery by only
1-2 %, where a gateway neighbour moved it from 0.94 to 0.89; a *fixed* displacement vector,
meanwhile, walked the node towards the mesh instead of away from it when the same scenario
was re-aimed at a 3x3 or 5x5 grid, which would have injected no fault while still being
scored as mobility. Stepwise movement was used rather than a single jump because a
teleporting node is indistinguishable from one node failing and another appearing: the
diagnostic signature of mobility is that a node loses its neighbours *one at a time*, in the
order the distance grows, where a failed node goes silent to all of them at once. Nothing in
the action menu could repair S3, because the mesh already transmitted at the maximum power
the model allows.

S6 was constructed as the literal union of the S2 and S5 event tuples, so that the three
scenarios could not drift apart under later edits; its ground-truth label was
`interference+grayhole`. Both faults lose part of the traffic, so the delivery ratio alone
cannot separate them, and naming either alone is scored wrong.

The sensitivity of each scenario was measured before the main runs, over ten seeds and two
non-LLM controllers, by counting how often the cheap anomaly check woke a controller at all.
S2, S4, S5 and S6 woke one in 10 of 10 runs; S1 in 2 of 10 and S3 in 3 of 10; the negative
control in 0 of 10. The cause is structural: 15 of the 16 nodes sent traffic and no single
node was a cut vertex, so a node that failed or departed cost its own 1/15 of the traffic
plus one TQ window of stale routing, which is below the trigger's 10 % threshold. This was
recorded in advance, with its consequence: on S1 and S3 a null result compares arms that
were rarely asked to act, and S3's contribution to the study is the false-accusation
measurement - the mobile node is honest - rather than recovery time.

## Environment record and the central parameter file

**Per-run environment record.** Every run wrote one environment record, flattened into the
run's own CSV row with an `env_` prefix: CPU model and core counts, total RAM, OS and
version, Python version and implementation, the version of every tracked library, the
**git commit hash** with a dirty flag, the LLM provider host, model id and whether a key was
present, and a UTC timestamp. Runs were spread over several days, so before any two runs
were pooled it was possible to prove they came from the same code and the same model
(threat L2). The record deliberately omits the API key, the machine name and the user name:
none is needed to reproduce a run, and all run records are published with the repository.

**One central parameter file.** All parameters of the experiment were collected in
`src/meshsim/parameters.py` and exported to `docs/parameter-table.md` and
`results/raw/parameters.csv` by one command. The file was built as a *registry* rather than
a copy: each entry names the module and attribute that holds the value and reads it live, so
the table in the paper is generated from the code and cannot drift from it. A governance
test lists every numeric module-level constant in the simulator that the registry does not
mention and fails while that list is non-empty, so a new parameter cannot enter the
experiment without also entering the paper's table. Parameters with no other home - the
controller check interval, the anomaly trigger, the validator's limits, the agent budget and
the seed lists - were defined in that file.

## Controllers

All controllers implemented one interface and were driven by one control loop, so the arms
of the comparison differed only in how they decided. Each controller received the same
observation (the telemetry snapshot plus the delivery ratio the gateway had counted over the
last two 5 s buckets and a running baseline), was asked at most 12 times per run
(`DECISION_BUDGET`), and returned a **diagnosed cause** together with at most
`MAX_CHANGES_PER_ROUND` actions from a fixed menu (`set_ogm_interval`, `set_tx_power`,
`set_channel`, `blacklist_neighbor`, `no_action`). A cause was part of the interface rather
than of the agents alone, because diagnosis accuracy is compared *between* the agents and
the tuned rules (H1). Where a planner named an action type without a value, the value was
supplied by bounded rules in code (halve the OGM interval while a fault persists and relax
it towards the default otherwise; raise transmit power only; rotate to the next allowed
channel), so that every applied number was auditable and no model was asked to tune a
parameter numerically.

**fixed** never changed anything. **rules** read the TQ values along the paths whose probes
were failing and used three contiguous bands: a near-zero link meant a node had gone silent
(`failure`); a degraded but living link meant interference, answered by moving the whole mesh
to another channel; links that were all healthy while probes failed meant a node that
forwarded control messages and discarded data (`blackhole` if nothing arrived, `grayhole`
otherwise), answered by blacklisting the relay common to the failing paths. An accusation
required corroboration from at least `RULES_MIN_FAILING_PATHS` failing paths.
**best_static** was told which scenario it was in - the only arm that was - and applied the
configuration a grid search had found best for that scenario, then never acted again; it is
reported as a hindsight ceiling and is not part of any hypothesis test.

**Tuning.** The rule thresholds were chosen by grid search on the tuning seeds (11-15),
which are disjoint from every seed used in a reported run. Candidates that produced any
false accusation, or any action in the negative control, were discarded outright; the
remainder were ranked by mean diagnosis accuracy, then by mean recovery time, then by the
number of actions applied. Every candidate's score was written to
`experiments/configs/rules_tuning.csv`. The best_static grid (OGM interval 0.5-5 s x
transmit power 15/20 dBm x channel 1/6) was searched the same way, on the same seeds,
maximising mean PDR per scenario, and recorded in
`experiments/configs/best_static_search.csv`.

## Validator and digital twin

The validator was plain Python with no model call, so that the same plan in the same state
always received the same verdict. It checked eight named properties: `action_legal`,
`gateway_protected`, `plan_size`, `connectivity`, `no_isolated_node`, `routes_exist`,
`overhead_budget` and `twin_replay`. All were evaluated on a deep copy of the mesh with the
plan applied; the control-traffic budget was expressed as a multiple of the all-defaults OGM
rate (1.5x), which made it independent of node count and run length.

Four of the properties - connectivity, isolation, routes and the forward replay - were
expressed as **differences** rather than as invariants: a plan violated them if it made that
aspect worse than leaving the mesh alone, measured by evaluating the same facts twice, once
on the untouched mesh and once on the copy. They had first been written as absolutes, and
the mobility scenario showed why that could not stand. Once a node has driven out of radio
range the mesh is no longer connected, one live node has no neighbours and no route, and no
configuration change can repair any of it; evaluated absolutely, a harmless mesh-wide
channel change was rejected on all four properties at once, none of which it had caused. A
safety layer that forbids every action once something is broken is not safe but inert, and
it would have made the agent arms appear most restrained in exactly the runs where restraint
is worthless. The three properties that concern only the plan itself - legality, gateway
protection and plan size - remained absolute, because they do not depend on the state. The
overhead budget remained absolute while the mesh was inside it, since a budget nothing can
exceed measures nothing, but a plan that *reduced* an existing overrun was permitted; without
that, an arm that had once applied an over-budget plan could never have applied anything
again, including the plan that brought the overhead back down.

The limit of the construction was recorded rather than worked around. The properties are
structural, so the validator could separate damaging plans from harmless ones but not
correct accusations from incorrect ones: blacklisting an honest relay that nobody depends on
violates nothing. One false accusation was observed in the pilot with the validator
enforcing. The defensible claim is therefore that the validator blocked plans that would
damage the mesh, not that it prevented false accusations.

The replay property ran the plan forward on a **digital twin** - a deep copy of the
network and the TQ table, continued from the current simulated instant for 20 s and sampled
every second, the worst sample deciding. The replay was necessary because the routing metric
lags the radio: moving a single node to another channel breaks its links immediately, but
the TQ table still holds the OGMs it received seconds earlier, so a static route check
approves the plan and only a forward replay sees the node end up with no route. The replay
was run twice, once with the plan and once with no plan from the same state and the same
seed, and only damage that appeared in the first and not the second counted - otherwise the
replay would have attributed to a plan whatever the next 20 s were going to bring anyway,
such as a node still walking out of range. The twin ran
**with the data plane switched off**, so it had no notion of delivery and could not
distinguish an attacker from an honest relay; the validator read only structural facts from
it. This was deliberate: a twin asked to predict delivery would have diagnosed the attack
itself, and the agents would then have been measuring the safety layer.

The validator was attached to every arm. For the baselines and the no-validator ablation it
ran in **shadow mode**: it recorded a verdict and the loop applied the plan regardless, and
an action applied against a verdict was counted as an unsafe change applied. Without that,
the metric would have been identically zero for every arm that has no safety layer and H4
would have had nothing to compare.

## Control loop and experiment runner

One run proceeded as follows: the simulation was advanced to the next decision instant and
**stopped**; the delivery ratio of the last two buckets was compared against a running
baseline that was updated only while no anomaly was active; if it had fallen by more than
10 % the telemetry snapshot was taken and the controller was asked; its plan was validated
and, if approved (or if the validator was in shadow mode), applied; then the simulation was
advanced again. No simulated time passed while a controller observed, decided or acted, so
the wall-clock cost of an LLM call could not reduce its PDR - decision latency was recorded
separately as a cost.

The runner built the matrix of (topology, scenario, controller, seed) cells, shuffled it with
a recorded order seed so that no controller occupied a contiguous block of the schedule, and
wrote **one CSV per run**; a cell whose file already existed was skipped, which made the
matrix resumable. The full decision log of every run - every observation point, diagnosis,
plan, verdict and applied action - was written to `logs/runs/<run_id>.json`. A cell that
raised was recorded as failed in `results/raw/manifest.jsonl` and the remaining cells
continued, so a missing row is visible in the analysis rather than silently absent.

## Topologies and the generalisation runs

The confirmatory runs used one topology, a 16-node 4x4 grid at 80 m spacing. Three further
topologies carried the generalisation runs: 9-node and 25-node grids, and a 16-node random
layout drawn once from a fixed layout seed. Layouts that came out disconnected were redrawn,
because a mesh already split in two has no path from some nodes to the gateway before any
fault and would start every run at about half the delivery ratio.

The random layout was drawn in a 340 m square rather than in the grid's own 240 m. Sixteen
uniformly random points in 240 m average 6.6 neighbours against the grid's 3.0, because
random points sit closer together than lattice points, so a mesh with twice the alternative
paths would have been compared against the grid and the difference would have been density
rather than randomness. The side length was chosen by measurement, at a mean degree of 3.38.
The residual difference is reported rather than removed: the random layout contains a
degree-1 leaf where the grid's minimum degree is 2.

Because a node identifier from the 4x4 grid means nothing in a 5x5 grid and nothing at all
in a random layout, each fault was aimed at a **role** instead: the gateway neighbour through
which the most other nodes routed, computed from the link graph before the run began, with
ties broken by identifier so the choice was reproducible. Hop counts were used as the proxy
for how much traffic a node would carry, because no TQ measurements exist before a run
starts. The interference zone, which is a region rather than a node, was re-centred on the
mesh's centre of mass; this was verified by effect rather than by coordinates, by asserting
that some link lost more than a healthy one after the event.

## Statistics

Median, range and inter-quartile range were reported for every metric and cell. Comparisons
used the two-sided Mann-Whitney U test with the Vargha-Delaney A12 effect size beside every
test, alpha = 0.05, and the Holm correction applied within each hypothesis family and never
pooled across hypotheses.

The procedures were implemented directly rather than taken from a library, because the data
makes ties the normal case rather than the exception: recovery time and time-to-isolate are
censored, so every run that never recovers is tied at the maximum, and the negative control
produces heavy ties near zero. Mid-ranks and the tie-corrected variance are therefore
required for the test to be valid, and the exact null distribution of U was enumerated
whenever both samples were small and untied, since the normal approximation is poor at n = 5.
Which of the two was used is reported with each result. A12's direction was fixed in one
place and read against the metric, since on a lower-is-better metric a hypothesis in the
predicted direction gives A12 below 0.5.

Each hypothesis was judged on three conditions together, as preregistered: the median in the
predicted direction, a Holm-adjusted p below 0.05, and an effect size of at least small. A
median in the wrong direction was reported as refuted; a median in the right direction
without significance or effect was reported as not supported, never as a weaker positive
claim.

## Control runs

Four controls were run before the main experiment, and all four passed. In the A/A control
the fixed controller was compared against itself on two disjoint seed sets with no fault
injected: p = 0.762 on delivery ratio, with A12 = 0.455. This is the only control that tests
the test, since both arms are the same controller, and a significant result would have meant
the pipeline manufactured differences through a leaked random state, a reused seed or an
order effect.

The positive control required a blackhole dropping everything on the only path to the
gateway. The 4x4 grid cannot express this, being 2-connected, so it was run on the 4-node
line topology with the gateway's only neighbour as the attacker; the nodes behind it lost
all delivery while every TQ remained at its pre-fault value. Every arm was woken in 5 of 5
runs, which establishes that the end-to-end probe pipeline can observe what the routing
metric structurally cannot.

The negative control injected no fault; every arm recorded zero false accusations and zero
unsafe changes applied. The perturbation control repeated the blackhole comparison on the
three secondary topologies and confirmed the direction of the result on each. The positive
and negative controls included the agent arm on the deterministic mock backend, so their
agent results concern the telemetry and the safety layer rather than any model, and both are
to be repeated against the frozen model before the main runs.

## Pilot

A pilot of two scenarios, three seeds and a shortened duration was run with the mock backend
before the main runs. It confirmed that all six arms complete, that the call budget holds
(29 calls in the busiest run against a permitted 36), and that the per-cell spread is small
within arms and bimodal between them - wide cells were wide because of a single discrete
decision, such as whether an unsafe plan was applied, rather than because of seed noise.

Running the preregistered H4 comparison on the pilot itself produced the most useful result:
on the overlap scenario the two arms were perfectly separated, A12 = 1.000, and the
hypothesis was still "not supported", because the smallest two-sided p attainable with three
seeds per group is 0.1. The same separation at ten versus ten gives p = 1.08 x 10^-5, below
the strictest Holm-adjusted threshold in the largest family. The preregistered seed count of
ten was therefore kept, and no design change was made as a result of the pilot.

## The language model and how it was frozen

All LLM-driven runs used one model, fixed before the confirmatory runs and recorded in
every result row. The model was **`mesh-qwen3b:v1`**, derived locally from `qwen2.5:3b`
(3.1 B parameters, Q4_K_M quantisation) through the repository's `Modelfile`, and served
by Ollama 0.40.17 on the same machine that ran the simulator.

The derived model exists for three reasons, each of which removes a way a run could
differ from another. First, **`num_ctx` was set to 8192**: Ollama's default context is
4096 tokens, and the longest prompt in the experiment is approximately 4 900 tokens, so
the default would have truncated the beginning of a prompt without reporting an error.
Second, **`temperature 0`** and a **fixed seed** were baked into the model rather than
passed per request, so a run could not be produced with a different decoding setting.
Third, the model identifier recorded in each CSV row then names the entire
configuration, not only the weights.

A local model was chosen over a hosted free tier for reproducibility and because the
hosted tiers' daily *token* limits, rather than their request limits, made a full pass
take weeks. The cost of that choice is model capability, which is recorded as a
limitation rather than treated as a confound: every LLM arm used the identical model,
context, temperature and seed, so the ablations remain internally valid.

Throughput was measured rather than assumed, on two prompts taken from the logs of
earlier mock runs. The model processed 39-45 prompt tokens per second and generated
9.5-10.3 tokens per second, giving **93 seconds per call**, of which 80-90 % was prompt
processing. This is a long-input, short-output workload: prompts averaged about 3 300
tokens against roughly 50 tokens of reply.

A separate measurement was needed because the token counts recorded in the prompt logs
come from a tokenizer-independent heuristic, which undercounts the model's own tokenizer
by a factor of about 1.5 (2 109 estimated against 3 267 actual on one monitor prompt).
The heuristic's counts remain in the logs for comparability with the mock runs; the
measured counts are used wherever cost or context is discussed.

## Verification before the confirmatory runs

Before the confirmatory matrix, the pipeline was exercised end to end against the frozen
model with a single run of the hardest scenario. This was a verification of the
apparatus and not an experiment: it had one run, no comparison arm, and no place in the
preregistered design, so nothing measured in it is reported as a result or used to
adjust any prompt, parameter or threshold.

What it established was that the model's replies parsed as the pipeline expects (the
model wraps JSON in code fences, which the existing extractor tolerates because it
matches braces from the first `{` rather than parsing the whole reply), that the control
loop closed with a real provider in place of the mock, and that the measured per-call
cost matched the estimate on which the run schedule was based.

Two defects in the apparatus were found and corrected at this point, neither of which
touches the experiment. The per-run prompt log was opened in append mode against a fixed
directory, so a run identifier repeated in a later batch appended to the earlier batch's
file; the log directory is now scoped to its batch. Separately, loading the `.env` file
in the runner's entry point caused a test that drove that entry point to query the real
provider instead of the mock; the test suite now pins the backend to the mock
unconditionally.

## Analysis procedure

Analysis was implemented in `experiments/analyze.py` as a transcription of the
preregistration rather than a place where choices were made. The module reads the raw
CSVs, selects the confirmatory topology, builds each hypothesis's family of comparisons
exactly as section 2 defines them, applies the Holm correction within each family, and
writes a report, a machine-readable summary and the tables as CSV. Raw data is only ever
read; every table is a derived artefact that can be regenerated.

Each hypothesis's overall verdict follows its preregistered aggregation rule: amendment
A9 for H2's ten comparisons, and amendment A10 for H3's and H4's families of two. A cell
that has not been run is recorded as a note rather than evaluated, so a partial matrix
produces an incomplete report instead of a misleading verdict.

Section 3's censoring substitution is applied when the values are read, not per
hypothesis: a run that never reached the event enters its sample at
`run_end − fault_time` and is counted as censored, for recovery time and for time to
isolate alike. A controller that never recovers, or never isolates the attacker, is
therefore measured at the maximum rather than omitted from the comparison. The censored
count is reported next to every median it affects. This was corrected on 2026-11-24 after
the confirmatory runs; see the deviation note below.

## Deviations from the preregistered analysis

### 2026-11-24 — analysis bug fixed to match the preregistered rule; no data changed

**What was wrong.** Section 3 censors two metrics: recovery time and time to isolate. A
run that never reaches the event "is recorded as the maximum possible value,
`run_end − fault_time` = 200 s, and counted separately as censored". The runner
implemented the second half of that rule and not the first: it wrote such a run as an
*empty* cell plus a `recovery_censored` / `isolate_censored` flag. `experiments/analyze.py`
read the values with a helper that skipped empty cells, so every censored run dropped out
of its sample instead of entering it at 200 s.

**Why it mattered.** Dropping a censored run does not lose a neutral data point. It
removes exactly the runs in which a controller *failed*, so every comparison was computed
on the subset where both arms succeeded, and the arm that failed more often was flattered
most. In two cells the effect was total: `agents` never isolated the attacker in any S4 or
S5 run, so H3 had zero values on the agents side and was reported as **not evaluated**
rather than tested, and `fixed` never recovered in any S2 run, so the S2 `agents` vs
`fixed` comparison was dropped from H2's family of ten.

**The fix.** `numbers()` in `experiments/analyze.py` now applies section 3's substitution:
if a value is absent *and* the run's censoring flag is set, the run enters the sample at
`duration_s − fault_time_s`, read from the row rather than hard-coded, so a batch with a
different run length gets the bound section 3 defines. A value that was measured is never
overridden; a blank with no flag set is still skipped; metrics with no censoring rule are
untouched. The censored count is now printed next to every median, in the hypothesis notes
and as a `censored` column in the descriptive tables, which is what section 3 asks for.
`experiments/figures.py` reads values through the same helper, so `fig_recovery.png` was
regenerated; the other four figures use no censored metric and are unchanged.

**No data changed.** Nothing under `results/raw/` was edited, deleted or re-run, and no
prompt, threshold, parameter, hypothesis or decision rule was touched. The pre-fix state
of the raw data, the analysis tables and the figures is commit `9c95e9b`, so every number
below can be diffed against what the buggy analysis produced. Verified: `results/raw/` is
byte-identical across the two commits.

**What moved.** The corrected analysis applies the same preregistered rules to a complete
sample, and it moves verdicts in both directions:

| | before the fix | after the fix |
|---|---|---|
| H1 | supported | supported (unchanged) |
| H2 | refuted — family of 9, 0 supported / 2 not supported / 7 refuted | refuted — family of **10**, **1 supported** / 1 not supported / 8 refuted |
| H3 | **not evaluated** | **refuted** (both comparisons; negative control still clean) |
| H4 | supported | supported (unchanged) |

Within H2, S2 `agents` vs `fixed` became evaluable and is the one comparison that meets
all three conditions of section 2 (median 32.5 s vs 200 s, Holm-adjusted p = 0.0075,
A12 = 0.10, large). H3 became refuted because the agents isolated the true attacker in
0 of 9 S4 runs and 0 of 8 S5 runs, against 10 of 10 for the tuned rules in S4 at a median
of 10 s. Neither movement was available to choose: the substitution is the preregistered
rule, and it was applied to every cell at once.

**Status.** Not an amendment. Section 3 was not changed and could not be — this is the
code being brought into line with text that was frozen on 2026-11-12. It is recorded here
rather than in preregistration section 9 for that reason: section 9 is for design changes,
and no design decision was made on 2026-11-24.

## Runs that did not complete, and malformed planner output

7 of the 420 attempted runs raised an exception and produced no row. All 7 are LLM-driven
pipeline arms, all 7 are in the attack and overlap scenarios, and none of the 210 runs of
the three non-LLM arms failed:

| controller | attempted | failed | share |
|---|---|---|---|
| `fixed`, `rules`, `best_static` | 70 each | 0 | 0 % |
| `single_agent` | 70 | 0 | 0 % |
| `agents` | 70 | 3 | 4.3 % |
| `agents_no_validator` | 70 | 4 | 5.7 % |

**One cause, in the planner's output.** Every one of the 7 ended in
`KeyError: unknown node id`. In 6 of them the planner put a *list* of node ids into the
`target` field, which takes exactly one: `'n11,n12,n13,n21,n22,n23,n31,n32,n33'`. In the
seventh it put `'1'`. The prompt log of the run before each crash shows the model naming
each node in its own action correctly, then collapsing all of them into a single action
with a comma-joined target when it was asked again. 4 of the 7 crashed on the retry that
follows a validator rejection (A4), 3 on the first planner call.

**Why it was fatal rather than counted.** `actions_from_dicts` validates the action
*kind* against the menu enum and drops anything outside it, which is why no run ever
applied an invented action type: across the 1 775 planner calls of the runs that
completed, **0** off-menu action kinds got through. The `target` field had no equivalent check: `Action.targets()` returns
it verbatim and `bounded_value` then calls `MeshNetwork.node()` on it unguarded, which
raises. The later `apply_action` *does* catch `KeyError` and records an apply error, so
the same bad target one stage downstream would have been counted instead of fatal. The
asymmetry is the bug: **the action type was constrained and the action target was not.**

**They are reported, not re-run.** The preregistration has no rule for a crashed run; see
the next subsection. The runner is resumable and skips runs whose CSV exists, so
re-running the batch would have retried exactly these 7 and nothing else. They are not a
random sample -- they are the runs in which the planner's output was worst -- so filling
them in after the verdicts were known would condition the sample on the outcome. The
affected cells therefore carry n = 9 (S4 `agents`, S4 `agents_no_validator`) or n = 8
(S5 `agents`) instead of 10, and `experiments/analyze.py` prints the count, the per-arm
share and the error of every one of them in section 3 of `results/analysis/results.md`,
generated from `results/raw/manifest.jsonl` rather than typed by hand.

**Which way the missing runs push.** Omitting them is conservative *for the agents*, not
against them. In each one the planner had just produced an unusable plan, so a completed
version would most plausibly have ended in a censored recovery and a censored isolation —
the maximum on both metrics. The two refutations are therefore, if anything, understated,
and the 7 missing runs cannot have manufactured them. Nothing is imputed on the strength
of that reasoning: an argument about direction is not a measurement, and section 3
censors runs that ran, not runs that never produced a row.

**Malformed answers that were survived.** Separately from the 7 crashes, the planner
returned something that could not be parsed as JSON 4 times in `agents` and 5 times in
`agents_no_validator`, and never in `single_agent`. Those 9 were caught: the run records
`malformed = True`, substitutes `no_action` and continues, so they cost a decision instead
of ending a run.

The denominators, over S1-S6: 2 557 LLM calls in total, of which 1 775 were planner calls
(351 + 431 invocations of the two pipeline arms, plus 279 and 363 validator-rejection
retries, plus `single_agent`'s 351 combined calls). The implied invocation counts match
the recorded `decision_points` exactly, which is the arithmetic check that A4's call
accounting held in practice.

So **16 planner answers were unusable at this model size**: 9 that could not be parsed,
survived, and 7 that parsed cleanly but named a target that does not exist, each of which
ended its run. That is the result, and it is reported under RQ4 rather than treated as
noise. Note that the 7 crashed runs wrote no row, so their own calls are not inside the
1 775 — the rate cannot be stated as a clean fraction of one denominator, and is not.

## What the preregistration says about a run that does not complete

**It says nothing.** There is no rule for a crashed or incomplete run anywhere in
sections 1-8 or in amendments A1-A10. The only exclusion rule in the document is section
8's, and it covers the pilot: "Pilot runs are written to `results/raw/pilot/` and are
excluded from all analyses." Nothing authorises excluding, replacing or re-running a
confirmatory run, and nothing sets a minimum n per cell.

Three things in the document nevertheless bear on it:

1. **The freeze rule** (header): "Design changes are allowed after the pilot (section 8)
   and **never after the main runs begin**." Deciding now whether to re-run the 7 would be
   a design decision taken with the verdicts already known — precisely what the freeze
   rule forbids, and precisely what amendments A9 and A10 were filed early to avoid.
2. **Section 4's resumability**: "the runner is resumable (a run whose CSV exists is
   skipped)". This is what makes a selective re-run a single command, and therefore what
   makes the restraint necessary rather than automatic.
3. **Section 3's treatment of absence**, twice over: a fault run with no diagnosis "scores
   **0.0** (failing to diagnose is not neutral)", and a run that never recovers "is
   recorded as the maximum possible value". The preregistration's consistent position is
   that a controller's failure to act is an outcome of that controller, not missing data.
   A crashed run is the same kind of event one level up — the arm failed to produce a
   usable decision at all — so it is reported as a result of the arm.

The gap is recorded here and in `docs/threats-to-validity.md` rather than closed by an
amendment, because any rule written now would be written knowing which runs failed and
which hypotheses they touch. For the decentralised work (`docs/decentralised-plan.md`) the
rule is preregistered *before* the runs: a run that raises is recorded as a failure of its
arm, re-run never, and the per-arm crash rate is a reported metric.

## Figures

Figures were produced with matplotlib at 200 dpi. The categorical palette was checked
with a validator rather than chosen by eye: all five hues lie within one lightness band,
clear a chroma floor, and keep a colour-vision-deficiency separation of dE 9.1 on the
worst adjacent pair. Because the worst adjacent pair separates by only dE 5.8 under
tritanopia, colour is never the sole channel -- each controller also carries a line
style, a marker and a hatch pattern, which additionally preserves the figures under
greyscale printing. The hindsight ceiling `best_static` is drawn as a neutral dashed
reference rather than taking a categorical colour, because it is a bound and not a
competitor.

No figure uses two y-axes. Where two metrics belong in one figure they are drawn as two
panels, so that no correlation is implied between scales that were never compared.
Recovery time is shown as box plots rather than bars of medians, because censored runs
pile up at the maximum and that feature of the distribution would be hidden by a bar;
the censored count is printed in the panel.

## Simulation parameters (filled in as they are implemented)

| Parameter | Value | Source |
|---|---|---|
| Transmit power (default / range) | 20 dBm / 5-20 dBm | EU regulatory ceiling of 100 mW for 2.4 GHz Wi-Fi (to cite) |
| Radio range at 20 dBm | 100 m | reference point of the range model |
| Path loss exponent n | 3.0 | typical outdoor/suburban value (free space 2.0) (to cite) |
| Wi-Fi channels | {1, 6, 11} | non-overlapping 2.4 GHz channels |
| Base packet loss per link | 0.02 | chosen so that a healthy mesh has PDR < 1 |
| Node spacing | 80 m | below the 100 m range, above half of it: neighbours link, next-but-one does not |
| Development topology | line G-A-B-C (4 nodes) | failure of A isolates B and C, giving an unambiguous first PDR figure |
| Results topology | 4x4 grid, 16 nodes, gateway at corner `n00` | diagonal 113 m > 100 m range, so every node has 2-4 neighbours |
| OGM interval (default / range) | 1.0 s / 0.5-5.0 s | batman-adv `orig_interval` default (to cite); range is the planner's action bound |
| TQ sliding window | 10 s (10 OGMs at the default interval) | chosen so TQ resolves to steps of 0.1 and decays within ~10 s |
| Route recomputation interval | 1.0 s | one decision round |
| OGM size | 52 bytes | batman-adv OGM 26 bytes plus headers (to cite) |
| Data packet size / rate | 512 bytes / 1 packet per second per source | project plan |
| Per-hop delay | 10 ms | constant; no queueing (A2, A8) |
| Warm-up before traffic | 10 s | one TQ window, excluded from all metrics |
| Recovery threshold | PDR back to 95% of the pre-fault level | project plan |
| Recovery must be sustained for | 2 buckets (10 s, one TQ window) | preregistration amendment A1, calibrated on the negative control |
| Fault injection time / run length | t = 100 s / 300 s | project plan |
| Attacker node (S4, S5) | n10, a gateway neighbour | carries a large share of traffic while leaving an alternative path |
| Grayhole drop fraction | 0.4 | inside the 30-50% band of assumption C2 |
| Interference zone (S2) | centre (160, 160) m, radius 100 m, +0.4 loss, channel 1 | one area of a 240 m grid; a 120 m radius would cover most of it |
| Simulated run length | 300 s | project plan |
| Fault injection time | t = 100 s | project plan |
| Topology sizes | 4 nodes (development), 16 nodes (results) | project plan |
| Probes per telemetry call | 5 | enough that a 40% grayhole is visible (p(all 5 arrive) = 0.08), few enough to stay cheap |
| Probe packet size | 64 bytes | reported separately from control overhead (T2) |
| Probe RNG seed | run seed + 10000 | separate stream, so measuring cannot perturb the run (T6) |
| Seeds per configuration | 10 | project plan |
| LLM temperature | 0 | project plan |
