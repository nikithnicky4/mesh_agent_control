# Exam script: Methodology and Experimental Setting

For the in-class seminar exam. 60 minutes, handwritten, one A4 cheat sheet allowed.

**How to use this.** Write the eleven numbered parts in order. Draw Figure 1 after part 4
and Figure 2 after part 6. Each part is one short paragraph. Target about 45 minutes of
writing, which leaves time for the figures and the final check.

**Length of parts 1 to 10: 999 words.** The references, figures and check list are not
counted, because you draw or copy them. At about 22 words a minute that is roughly 45
minutes of writing.

---

## The script

### 1. Opening

We tested how to control a wireless mesh network, or WMN, while it runs. We simulated a
batman-adv like protocol [1]. We asked whether agents using a large language model, or
LLM, can find a fault's cause and repair it safely. Related work uses large LLMs with one
central controller [2], [3]. After supervisor feedback, our differentiator is small edge
LLMs with no coordinator. The centralised agent team is our baseline. A distilled dataset
is a further contribution.

### 2. Study overview

We froze four hypotheses before any confirmatory run. H1 says the agents beat tuned rules
at naming the cause in S6. H2 says the agents restore delivery faster than the fixed and
the rule based arm. H3 says the agents isolate the attacker faster, with no false
accusation in the control. H4 says removing the validator raises unsafe changes and lowers
delivery. Each hypothesis needed the predicted median direction, an adjusted p below 0.05,
and a small effect size. Failing the direction means refuted. Failing only the others
means not supported. H5 on decentralisation and H6 on model size will be added to the
preregistration before those runs.

### 3. Environment

All runs used one laptop, so the machine cannot differ between arms. It had an Intel Core
i5-1235U, with 10 physical and 12 logical cores, and 15.7 GB of memory. It had integrated
graphics only, so no graphics processing unit, or GPU, was available. We ran CPython
3.14.4 with NetworkX and SimPy. The frozen model was a local Qwen 2.5 model of 3 billion
parameters. We set temperature to 0, because the preregistration demands one deterministic
setting.

### 4. Test objects

The confirmatory runs used a 16 node grid of 4 by 4 at 80 m spacing. We chose 80 m because
the radio range is 100 m. Orthogonal neighbours therefore link, and diagonals at 113 m do
not. We used six fault scenarios and one no fault object. They were node failure,
interference, mobility, a blackhole and a grayhole. S6 combines interference with a
grayhole. Our attacker was a trusted insider with no stolen key. It
broadcast originator messages, or OGMs, honestly, but dropped the data it forwarded. The
transmit quality metric, or TQ, uses only OGMs, so it cannot see this.

**[FIGURE 1 GOES HERE]**

### 5. Procedure

One run lasted 300 s of simulated time, with the fault at 100 s. That gives 200 s of
observation after the fault. A cheap non LLM check ran every 5 s and woke the controller
on a 10 % delivery drop. Every arm had 12 decision opportunities, so opportunity is not
confounded with method. Simulated time stopped while a controller decided, so a slow model
cannot look worse. The matrix was six scenarios by six controllers by ten seeds, giving
360 runs. Seeds were reused across controllers, and tuning seeds were disjoint. A
pilot of two scenarios and three seeds came first. Four controls ran before the main runs:
A/A, positive, negative and perturbation. A failing control stops the experiment.
Everything ran in simulation on our own machine.

### 6. Controllers

Six arms shared one control loop, so only deciding differed. Fixed never changed the
defaults. Tuned rules applied thresholds to the same telemetry. We grid searched its five
thresholds over 180 candidates, on the tuning seeds only. Three failing paths must share a
relay before we blacklist it, because one is noise. Best static knew the scenario, so it
is a hindsight ceiling. The agents arm used a monitor agent for the cause and a planner
for the action type. Code chose every number. The validator was plain Python, checking
eight properties and a digital twin replay. Two ablations complete the set: one cannot
block, one merges both agents.

**[FIGURE 2 GOES HERE]**

### 7. Proposed decentralised design

We will run one small agent on each node, seeing only local telemetry. That means its own
settings and its own TQ to one hop neighbours. It also means what those
neighbours advertise, and probes it sent itself. The primary design will add no new
messages, so it reads only the OGMs already sent. An action will target the node itself or
one direct neighbour, and a blacklist is local. A local validator will check every action,
including that the target is one known node. We will compare models of 0.5, 1.5 and 3
billion parameters. We will also build a distilled dataset of local observation, true
cause and correct action.

### 8. Metrics

We defined every metric before the runs. Packet delivery ratio, or PDR, is delivered over
sent data packets, excluding the first 10 s of warm up. Recovery time runs from the fault
until PDR reaches 0.95 of its pre fault value. It must hold there for two buckets of 5 s.
A run that never reaches it is censored at 200 s, and we report that. Diagnosis accuracy
is correct causes over diagnoses made. A run with no diagnosis scores 0.0, so
silence is not neutral. Time to isolate ends when an applied action blacklists the true
attacker. A false accusation is an applied blacklist naming an honest node. Unsafe changes
applied counts applied actions breaking a validator property, measured in shadow mode for
every arm.

### 9. Statistics

We report the median, range and interquartile range for every cell. We avoid means as
headline numbers, because recovery time is censored and skewed. Each comparison used a two
sided Mann Whitney U test [4]. It assumes no distribution and tolerates ties. We report
the Vargha Delaney effect size, written A12, beside every test [5].
Its thresholds are 0.56 small, 0.64 medium and 0.71 large. The level was 0.05, and we
applied the Holm correction inside each family [6]. Family sizes were fixed in advance.

### 10. Threats to validity

For conclusion validity, ten seeds per cell limit power, so we froze the hypotheses and
corrected for multiple tests. For internal validity, unequal tuning effort would flatter
the agents, so we tuned the rules on disjoint seeds. For construct validity, the validator
checks structural safety only, so it cannot prevent a false accusation. For external
validity, this is a simulation with no medium access control, or MAC, layer. The radio is
therefore modelled coarsely.

### 11. References

[1] Open-Mesh project. batman-adv documentation.

[2] Ma, Luo, Maatouk, Ying and Sha. Configuring industrial wireless mesh network via
dual-mind reasoning. 2026.

[3] Liu, Xie, Chen and Cui. NetConfArena: closed-loop network configuration with LLM
agents. 2026.

[4] Mann and Whitney. On a test of whether one of two random variables is stochastically
larger than the other. 1947.

[5] Vargha and Delaney. A critique and improvement of the CL common language effect size
statistics. 2000.

[6] Holm. A simple sequentially rejective multiple test procedure. 1979.

---

## Figure 1

Draw after part 4. Seven boxes. About 4 minutes.

```
 +------------+
 | Parameter  |\
 | registry   | \
 +------------+  \    +-------------------------------------------+
                  >-->|  ONE RUN   300 s, fault at 100 s          |
 +------------+  /    |                                           |
 | Run matrix | /     |  +-----------+  telemetry  +-----------+  |
 | topology,  |/      |  | Simulator | ----------> |Controller |  |
 | scenario,  |       |  | OGM, TQ,  |             | diagnose, |  |
 | controller,|       |  | routing,  | <--+        | plan      |  |
 | seed       |       |  | traffic   |    |        +-----------+  |
 +------------+       |  +-----------+    |              |        |
                      |                   | approved     | plan   |
                      |                   | apply        v        |
                      |            +----------------------------+ |
                      |            | Validator                  | |
                      |            | 8 properties + twin        | |
                      |            +----------------------------+ |
                      |                   |         ^             |
                      |          rejected |         |             |
                      |          property +---------+             |
                      |          broken, back to controller       |
                      +-------------------------------------------+
                                        |
                                        v
                             +---------------------+
                             | Per-run CSV         |
                             | metrics, cost, env  |
                             +---------------------+
                                        |
                                        v
                             +---------------------+
                             | Statistics          |
                             | median, IQR,        |
                             | Mann Whitney U,     |
                             | A12, Holm           |
                             +---------------------+
```

**Caption.** Fig. 1. The experimental pipeline. One run is fully determined by the
parameter registry and the run matrix. It writes one CSV row, and all statistics come from
those rows.

**Line for the text.** Fig. 1 shows how fixed settings become one row of results, with
rejected plans going back to the controller.

## Figure 2

Draw after part 6. Eight boxes. About 4 minutes.

```
     CENTRALISED  (baseline)            DECENTRALISED  (proposed)

  +--------------------------+       +--------------------------+
  |  Whole mesh, 16 nodes    |       |  Node A                  |
  |  all telemetry           |       |  own links + 1 hop       |
  +--------------------------+       |  +--------------------+  |
               |                     |  | small agent        |  |
               v                     |  | local validator    |  |
  +--------------------------+       |  +--------------------+  |
  |  Central monitor agent   |       +--------------------------+
  |  + central planner       |                  |
  +--------------------------+            only the OGMs
               |                          already sent
               v                                |
  +--------------------------+       +--------------------------+
  |  Central validator       |       |  Node B                  |
  |  global properties       |       |  own links + 1 hop       |
  +--------------------------+       |  +--------------------+  |
               |                     |  | small agent        |  |
               v                     |  | local validator    |  |
   blacklist applies to ALL          |  +--------------------+  |
                                     +--------------------------+
                                        blacklist is LOCAL

          ONE COORDINATOR                  NO COORDINATOR
```

**Caption.** Fig. 2. The centralised baseline beside the proposed decentralised design.
Each node on the right sees only its own links and one hop. A blacklist there affects only
that node's own traffic.

**Line for the text.** Fig. 2 shows that we move the agent and the validator onto every
node, and remove the coordinator.

---

## Final check list, for the last 5 minutes

1. Did I write any result, verdict or outcome number? Cross it out. This exam asks for
   method only.
2. Is every "will" only about the decentralised runs? Everything already done is past
   tense.
3. Did I write that H5 and H6 "will be added" to the preregistration? Never write that
   they are frozen.
4. Is every abbreviation defined at first use? Check WMN, LLM, OGM, TQ, PDR, GPU, MAC and
   A12.
5. Are both figures drawn, numbered, captioned and mentioned in the text?
6. Does every citation appear in the text and in the list? Check [1] to [6].
7. Does each key number have a short reason? Check 80 m, 100 m, 10 s, 12, 300 s, 100 s,
   three paths and 0.05.
8. Are all eleven parts present and in order?
9. Read the three longest sentences. Split any sentence over about 20 words.
10. Check the hard words against the spelling list on the cheat sheet.
