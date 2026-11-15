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
| A8 | End-to-end delay is `hops * 10 ms`, a constant per hop. No queueing, no transmission time, no contention. | Follows from A2 (no MAC layer). Delay therefore measures *path length*, which is the only part of it a controller can influence; it is not claimed to be a realistic latency figure. | implemented |
| A6 | A link additionally requires both endpoints to be on the **same Wi-Fi channel**, chosen from the non-overlapping set {1, 6, 11}. Interference zones are circular areas that add loss on one channel (or on all channels, for a broadband emitter). | Makes `set_channel` a genuine trade-off instead of a free action: moving the whole mesh off a noisy channel helps, moving a *single* node off it isolates that node. That is precisely the class of unsafe plan the validator must reject, so the safety layer has something real to catch. | implemented |
| A7 | A node in state `down` transmits nothing and therefore has **no links at all**; it is absent from the link graph rather than present with degree 0. | Matches the failure scenario S1 (a node is switched off, not merely silent on the data plane) and keeps "isolated node" meaning one thing only: a live node that has lost all neighbours. | implemented |

## B. Routing protocol (simplified batman-adv)

| # | Assumption | Reason | Status |
|---|---|---|---|
| B1 | Each node broadcasts an **OGM** every `ogm_interval`, default **1.0 s** (real batman-adv `orig_interval` default is 1000 ms), with a random start offset so broadcasts are not synchronised. | Use real defaults where they exist. The offset mirrors batman-adv's jitter and prevents an artefact where every node transmits at exactly the same instants. | implemented, verify |
| B2 | **TQ** = share of expected OGMs actually received over a sliding **time** window (default 10 s), measured locally at the receiver, instead of batman-adv's real TQ (echo/hop penalty/asymmetry penalty arithmetic). | The paper needs a metric that (a) degrades under loss and (b) is blind to data-plane dropping, which is exactly the property the attack exploits. The simplified TQ keeps both properties. A *time* window rather than a count of the last N OGMs is essential: a failed node sends nothing, so a count-based window would never age out and its TQ would stay frozen at its last value instead of decaying to 0. | implemented |
| B3 | Next hop = neighbour with the best **path TQ** (product of per-hop TQ), recomputed every 1 s from the union of the nodes' local TQ tables, no OGM re-broadcast bookkeeping per originator. Routing sees **only the TQ table**, never the true link graph. | Equivalent decision rule, far less state. Computing one shortest-path tree rooted at the gateway (max product = min sum of `-log TQ`) also makes hop-by-hop forwarding loop-free, which independent greedy per-node choices would not be. Routing from the TQ table only is what makes detection take time: a dead node is still routed through until its receptions age out, so the OGM interval genuinely trades detection speed against overhead. | implemented |
| B5 | A run has a **10 s warm-up** in which OGMs flow but no data is sent, and the expected-OGM count uses `min(window, now)`. | Without it the first seconds of every run would report near-zero TQ and no routes, i.e. a mesh that looks broken before it has converged. The warm-up is excluded from all reported metrics. | implemented |
| B4 | No ARP, no DHCP, no fragmentation, no multi-interface/bridge handling. | Out of scope. | planned |

## C. Threat model

| # | Assumption | Reason | Status |
|---|---|---|---|
| C1 | The attacker is an **insider node** already part of the mesh (no key compromise, no Sybil, no jamming). | Matches the gap in related work: a routing-honest / data-dishonest node that TQ cannot detect. | planned |
| C2 | **Blackhole** forwards OGMs normally but drops 100% of forwarded *data*; **grayhole** drops a fraction (30-50%). An attacker never drops the packets it generates itself. | Blackhole is the clear case, grayhole the ambiguous one that overlaps with interference (S6). Dropping its own traffic would harm nobody and is not part of the threat model. | implemented |
| C3 | The attacker does not adapt to the controller (no game-theoretic reaction). | Keeps the result interpretable; adaptive attackers are future work. | planned |
| C4 | Telemetry returned by tools is **untrusted**: values and free-text fields (hostname, log text) may be attacker-controlled (S7 prompt injection). | This is the security contribution of the safety layer. | implemented (carrier), planned (S7) |

## T. Telemetry tools (what a controller or an agent may observe)

| # | Assumption | Reason | Status |
|---|---|---|---|
| T1 | A probe is **one-way**: it counts as delivered when it reaches the destination; no reply path is simulated. | The monitoring host learns out of band what each node received. A real `ping` would need the reply to survive as well and would show roughly twice the loss of a data packet over the same path, which would make probe loss and PDR incomparable - and comparing them is exactly how a data-plane fault is told apart from a control-plane one. | implemented |
| T2 | Probe packets cost **no airtime**: the model has no medium contention, so their only cost is their count, reported per run as `probe_packets_sent`. | Keeps the frozen definition of control overhead (OGM bytes, preregistration §3) untouched while still reporting what the measurement cost. A real deployment would pay airtime for probes; stated as a limitation. | implemented |
| T3 | Telemetry is **instantaneous**: a whole snapshot is taken at one simulated instant, and no simulated time passes while a controller observes, thinks or applies (D1). | Otherwise the LLM arms would lose packets for being slow, i.e. the comparison would measure API speed rather than control quality. Real decision latency is logged separately for RQ4. | implemented |
| T4 | A route between two **non-gateway** nodes is spliced from their two gateway routes at their first common node. | The routing table is one shortest-path tree rooted at the gateway, so this is the path that tree already implies - it invents no second routing computation. Needed because localising a fault means probing *intermediate* nodes, not only the gateway. | implemented |
| T5 | Tools expose **no ground truth**: never `Node.state`, `Node.behaviour`, `data_drop_probability`, the true link graph, or a packet's drop reason. A probe reports that nothing arrived, never who ate it. | A tool that reported the cause would answer RQ1 for free. Enforced by a test that serialises a whole snapshot in every scenario and asserts no cause word appears in it. | implemented |
| T6 | Probes draw from a **separate RNG** (run seed + 10000), never the simulation's own stream. | Otherwise the act of measuring would shift every later random draw, so a controller that probes more would face a different fault realisation than one that probes less, and the comparison would be confounded. Tested: a run with 500 extra probes at the half-way point produces an identical summary. | implemented |

## D. Agents and cost

| # | Assumption | Reason | Status |
|---|---|---|---|
| D1 | **Simulation time pauses while agents think**; real wall-clock latency is logged separately as a metric. | Otherwise results would mix LLM API speed (not a property of the method) into PDR. Decision latency is still reported for RQ4. | planned |
| D2 | Agents are invoked **event-triggered** by a cheap non-LLM anomaly check, not every second. | Keeps LLM calls (and cost) low; the number of triggers is logged. | planned |
| D3 | The LLM chooses the **action type** only; numeric values come from bounded rules (e.g. OGM interval 0.5-5 s). | Related work (LLMNet) found plain LLMs weak at numeric tuning; this also makes every applied value auditable. | planned |
| D4 | Temperature 0 and one fixed model version for all final runs; provider, model id and date recorded in every CSV. | Reproducibility. Note: temperature 0 is not bit-exact determinism on hosted models - stated as a limitation. | planned |
