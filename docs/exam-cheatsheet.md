# A4 CHEAT SHEET — Methodology and Experimental Setting

**ORDER** 1 Opening · 2 Study overview · 3 Environment · 4 Test objects · **FIG 1** ·
5 Procedure · 6 Controllers · **FIG 2** · 7 Decentralised · 8 Metrics · 9 Statistics ·
10 Threats · 11 References

**HYPOTHESES** (one sentence each, NO verdicts)
H1 diagnosis, S6, agents beat tuned rules at naming the cause.
H2 recovery, S1–S5, agents faster than fixed and rules.
H3 security, S4/S5, agents isolate attacker faster + zero false accusation in control.
H4 safety, removing validator raises unsafe changes and lowers delivery.
H5 decentralised, H6 model size → **"will be added to the preregistration"**. NOT frozen.
**3-CONDITION RULE** predicted median direction + adjusted p < 0.05 + effect ≥ small.
Fail direction = refuted. Fail only others = not supported.

**NUMBERS + REASON**
80 m spacing ← range 100 m, diagonals 113 m do not link · 16 nodes, 4×4 grid
300 s run, fault 100 s ← 200 s observation after fault · warm up 10 s
check every 5 s, wakes on 10 % drop · 12 decisions per run, ALL arms ← cost + fairness
6 scen × 6 ctrl × 10 seeds = 360 runs · tuning seeds disjoint · pilot 2 scen × 3 seeds
180 rule candidates · 3 failing paths to accuse ← one path is noise
8 validator properties + digital twin · recovery 0.95×, 2 buckets of 5 s, censored 200 s
no diagnosis = 0.0 · OGM 52 B · alpha 0.05 · A12 0.56 / 0.64 / 0.71
i5-1235U, 10 physical + 12 logical cores, 15.7 GB, NO GPU · CPython 3.14.4 · Qwen 2.5 3B
temperature 0 · decentralised model sizes 0.5B / 1.5B / 3B

**ABBREVIATIONS — define at first use**
WMN wireless mesh network · LLM large language model · OGM originator message ·
TQ transmit quality · PDR packet delivery ratio · GPU graphics processing unit ·
MAC medium access control · A12 Vargha Delaney effect size

**CONTROLLERS** fixed · tuned rules · best static (hindsight ceiling) · agents (monitor
+ planner, code picks numbers) · validator (plain Python, no model call) · 2 ablations
(one cannot block, one merges agents)
**DECENTRALISED** one agent per node · local telemetry only (own settings, own TQ to
1 hop, what neighbours advertise, own probes) · NO new messages · target = self or one
direct neighbour · blacklist LOCAL · validator checks target is one known node ·
0.5B/1.5B/3B · distilled dataset: observation → cause → action
**CONTROLS** A/A · positive · negative · perturbation. A failing control stops it.
**ETHICS** simulation only, own machine, no real network.
**THREATS** conclusion: 10 seeds limit power → froze hypotheses, Holm. internal: tuning
on disjoint seeds. construct: validator structural, cannot stop false accusation.
external: simulation, no MAC layer, radio coarse.

**FIG 1** registry + matrix → [sim → controller → validator] → CSV → statistics
```
[registry]\                                   +-> [CSV] -> [statistics]
           >-> [ sim -> controller -> validator ]
[matrix]  /        ^__ approved: apply   |__ rejected: property broken
```
**FIG 2** centralised vs decentralised
```
 CENTRAL                        DECENTRAL
 [mesh 16 nodes] -> [monitor    [node A: agent + validator]
   + planner] -> [central          | only OGMs already sent
   validator] -> blacklist ALL  [node B: agent + validator]
 ONE COORDINATOR                blacklist LOCAL / NO COORDINATOR
```

**REFERENCES** [1] Open-Mesh, batman-adv docs. [2] Ma et al., industrial WMN dual-mind,
2026. [3] Liu et al., NetConfArena, 2026. [4] Mann & Whitney, 1947. [5] Vargha &
Delaney, 2000. [6] Holm, 1979.

**OPENERS** "We tested …" · "We froze four hypotheses before …" · "All runs used one
laptop, so …" · "The confirmatory runs used …" · "One run lasted …" · "Six arms shared
one control loop, so …" · "We will run one small agent on each node …" · "We defined
every metric before the runs." · "We report the median, range and …" · "For conclusion
validity, …" · "Fig. 1 shows …" · "Fig. 2 shows …"

**SPELLING — 25 WORDS** transmit · interference · preregistration · decentralised ·
coordinator · validator · threshold · censored · deterministic · neighbour · hypothesis ·
hypotheses · simulated · parameter · telemetry · corroboration · accusation · ablation ·
reproducible · confirmatory · originator · delivery · separate · occurred · analysis

**LAST 5 MIN** 1 no results/verdicts · 2 past tense, "will" only for decentralised ·
3 H5/H6 "will be added" · 4 all abbreviations defined · 5 both figures drawn + captioned ·
6 [1]–[6] in text and list · 7 reason beside each number · 8 all 11 parts in order ·
9 split sentences over 20 words · 10 check spelling list
