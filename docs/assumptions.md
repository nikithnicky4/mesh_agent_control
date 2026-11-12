# Simplifying assumptions

Every simplification of the real system is listed here with a reason, so the paper can state
its own limits. Status: `planned` = agreed in the project plan, not implemented yet;
`implemented` = present in the code; `verify` = needs a citation before it goes in the paper.

## A. Simulator scope

| # | Assumption | Reason | Status |
|---|---|---|---|
| A1 | Discrete-event simulation in Python (SimPy) at **1 s resolution**, not a packet-level wireless simulator (ns-3) and not real hardware. | The research object is the *control loop* (diagnosis -> plan -> validate -> apply), not the PHY/MAC layer. 1 s matches the batman-adv OGM interval, so control decisions are visible at this resolution. | planned |
| A2 | No MAC layer: no CSMA/CA, no backoff, no collisions, no queueing delay. Interference is modelled as **extra per-link loss probability** in a noisy area. | Keeps the model explainable by hand. The controller only ever observes loss and delivery, which is what the loss model produces. | planned |
| A3 | A link exists iff `distance(u, v) < range(tx_power)`, i.e. a **unit-disk model** with a deterministic radius per transmit power. The radius follows the log-distance path loss model, `range = 100 m * 10**((P - 20 dBm) / 30)` (path loss exponent n = 3), so -9 dB halves the range. | Standard simplification in mesh-control literature; makes the effect of `set_tx_power` directly interpretable (radius grows -> more neighbours -> more overhead) and hand-checkable. | implemented |
| A4 | Links are **symmetric** (if u hears v, v hears u). Where the two nodes differ in transmit power, the link uses the **smaller** of the two ranges. | batman-adv actually measures both directions (TQ is bidirectional); asymmetry would add a failure cause we do not study. Taking the minimum makes symmetry true by construction rather than by convention. | implemented |
| A5 | Packet loss per link is i.i.d. Bernoulli with `p = min(1, base_loss + interference_loss)`, no fading, no bursts. Default `base_loss = 0.02`. | Simplest model that still produces the symptom the controller must react to. Noted as a limitation. | implemented |
| A6 | A link additionally requires both endpoints to be on the **same Wi-Fi channel**, chosen from the non-overlapping set {1, 6, 11}. Interference zones are circular areas that add loss on one channel (or on all channels, for a broadband emitter). | Makes `set_channel` a genuine trade-off instead of a free action: moving the whole mesh off a noisy channel helps, moving a *single* node off it isolates that node. That is precisely the class of unsafe plan the validator must reject, so the safety layer has something real to catch. | implemented |
| A7 | A node in state `down` transmits nothing and therefore has **no links at all**; it is absent from the link graph rather than present with degree 0. | Matches the failure scenario S1 (a node is switched off, not merely silent on the data plane) and keeps "isolated node" meaning one thing only: a live node that has lost all neighbours. | implemented |

## B. Routing protocol (simplified batman-adv)

| # | Assumption | Reason | Status |
|---|---|---|---|
| B1 | Each node broadcasts an **OGM** every `ogm_interval`, default **1.0 s** (real batman-adv `orig_interval` default is 1000 ms). | Use real defaults where they exist. | verify |
| B2 | **TQ** = share of expected OGMs actually received over a sliding window, instead of batman-adv's real TQ (echo/hop penalty/asymmetry penalty arithmetic). | The paper needs a metric that (a) degrades under loss and (b) is blind to data-plane dropping, which is exactly the property the attack exploits. The simplified TQ keeps both properties. | planned |
| B3 | Next hop = neighbour with the best **path TQ** (product of per-hop TQ), recomputed per round, no OGM re-broadcast bookkeeping per originator. | Equivalent decision rule, far less state. | planned |
| B4 | No ARP, no DHCP, no fragmentation, no multi-interface/bridge handling. | Out of scope. | planned |

## C. Threat model

| # | Assumption | Reason | Status |
|---|---|---|---|
| C1 | The attacker is an **insider node** already part of the mesh (no key compromise, no Sybil, no jamming). | Matches the gap in related work: a routing-honest / data-dishonest node that TQ cannot detect. | planned |
| C2 | **Blackhole** forwards OGMs normally but drops 100% of forwarded *data*; **grayhole** drops a fraction (30-50%). | Blackhole is the clear case, grayhole the ambiguous one that overlaps with interference (S6). | planned |
| C3 | The attacker does not adapt to the controller (no game-theoretic reaction). | Keeps the result interpretable; adaptive attackers are future work. | planned |
| C4 | Telemetry returned by tools is **untrusted**: values and free-text fields (hostname, log text) may be attacker-controlled (S7 prompt injection). | This is the security contribution of the safety layer. | planned |

## D. Agents and cost

| # | Assumption | Reason | Status |
|---|---|---|---|
| D1 | **Simulation time pauses while agents think**; real wall-clock latency is logged separately as a metric. | Otherwise results would mix LLM API speed (not a property of the method) into PDR. Decision latency is still reported for RQ4. | planned |
| D2 | Agents are invoked **event-triggered** by a cheap non-LLM anomaly check, not every second. | Keeps LLM calls (and cost) low; the number of triggers is logged. | planned |
| D3 | The LLM chooses the **action type** only; numeric values come from bounded rules (e.g. OGM interval 0.5-5 s). | Related work (LLMNet) found plain LLMs weak at numeric tuning; this also makes every applied value auditable. | planned |
| D4 | Temperature 0 and one fixed model version for all final runs; provider, model id and date recorded in every CSV. | Reproducibility. Note: temperature 0 is not bit-exact determinism on hosted models - stated as a limitation. | planned |
