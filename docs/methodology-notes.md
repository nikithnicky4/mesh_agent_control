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
TQ values, maximised by minimising the sum of their negative logarithms, which allowed
a single Dijkstra run rooted at the gateway to produce every node's best path; because
all routes were prefixes of one shortest-path tree, hop-by-hop forwarding was loop-free
by construction. The routing computation used only the measured TQ tables and not the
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

## Planned: environment record and central parameter config

*(agreed 2026-11-12, to be implemented with the experiment runner on D3 — before the
controllers exist, because once three controllers are written the parameters multiply and a
single parameter table stops being extractable.)*

**Per-run environment record.** Every run will write one `environment` record next to its
CSV containing: CPU model and core count, total RAM, OS and version, Python version, the
version of every pinned library, the **git commit hash** (plus a dirty flag), the LLM
provider, model id and temperature, and the UTC timestamp. Purpose: runs are spread over
several days, so before any two runs are pooled it must be possible to prove they came from
the same code and the same model (threat L2 in `docs/threats-to-validity.md`). It needs
`psutil` for the RAM figure; `psutil` and `scipy` are not yet pinned in `requirements.txt`
and must be added deliberately **before the pilot**, not after.

**One central parameter config.** All simulation and controller parameters will live in a
single file (`src/meshsim/parameters.py`, one frozen dataclass tree), which every module
reads instead of defining its own module-level constant. It will expose `to_table()`,
exporting the parameter table of the paper directly to `docs/parameter-table.md` and to
`results/raw/parameters.csv`, so the table in the paper can never drift from the values the
code actually ran with. The constants currently living in `network.py`, `protocol.py`,
`traffic.py`, `metrics.py` and `simulation.py` will move there and be re-exported for
compatibility.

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
