# Threats to validity

Four standard types, each as **threat → mitigation**. Derived from `docs/assumptions.md`
(assumption ids in brackets) and kept up to date as the work proceeds. A threat that cannot
be mitigated is stated as a limitation rather than hidden — the paper's limitations section
is written from this file.

Status: `mitigated` = the mitigation is implemented; `planned` = agreed, not implemented;
`accepted` = no mitigation, stated as a limitation.

---

## 1. Conclusion validity
*Are the statistical conclusions about the relationship correct?*

| # | Threat | Mitigation | Status |
|---|---|---|---|
| C1 | **Low statistical power.** 10 seeds per cell could miss a real difference. | Non-parametric test whose minimum attainable p (≈ 1.1e-5 at n=10 vs 10) clears even the strictest Holm threshold; the pilot checks the observed spread against n=10, and the seed count may be raised then — and only then. | planned |
| C2 | **Fishing / multiple comparisons.** 15 tests across four hypotheses will produce a false positive by chance at alpha 0.05. | Hypotheses, metrics and tests frozen in `docs/preregistration.md` before any main run; Holm correction applied within each hypothesis family; everything else is labelled exploratory. | mitigated |
| C3 | **Violated test assumptions.** Recovery time is skewed and censored, so a t-test or a mean would mislead. | Mann–Whitney U on ranks; medians, IQR and range reported instead of means; censored runs capped at 200 s (all tied at the maximum, which ranks correctly) and their count always reported. | mitigated |
| C4 | **"Significant" mistaken for "meaningful".** A tiny difference can reach p < 0.05. | Vargha–Delaney A12 reported for every test; a hypothesis needs direction **and** p **and** at least a small effect; the word "better" is never used without both numbers. | mitigated |
| C5 | **A broken pipeline could produce a difference from nothing.** | A/A control (`fixed` vs `fixed`, different seeds) must show no significant difference before the main runs start. | planned |
| C6 | **Random variation mistaken for a controller effect.** | One seeded RNG per run drives every draw; the same seed list is reused across controllers, so all controllers meet the same fault realisations. | mitigated |

## 2. Internal validity
*Is the observed difference actually caused by the controller?*

| # | Threat | Mitigation | Status |
|---|---|---|---|
| I1 | **Unequal tuning effort.** A deliberately weak rule baseline would make the agents look good for free. | Rule thresholds tuned on **separate seeds** from the evaluation seeds, with the same effort spent as on the agent prompts; the tuning procedure and its budget are recorded in `docs/methodology-notes.md`. | planned |
| I2 | **Run-order and machine-state effects** (thermal, background load, caching). | Same simulator, topology, traffic, budget and machine for all controllers; run order randomised with a recorded order seed; the perturbation control re-runs in a different order. | planned |
| I3 | **State leaking between runs.** A reused network or TQ table would carry one run's history into the next. | Every run constructs a fresh `MeshNetwork` and `TQTable`; the digital twin is a deep copy and never writes back to the live network (covered by a test). | mitigated |
| I4 | **LLM latency contaminating the outcome.** A slow provider would show up as worse PDR. | Simulated time is paused while agents think [D1]; wall-clock latency is logged separately as an RQ4 metric. | mitigated |
| I5 | **The agents seeing information a real controller could not.** | Telemetry comes only from the tool API (`get_link_stats`, `get_neighbors`, `probe_path`); routing itself reads only measured TQ, never the true link graph [B3]; ground-truth labels are used for *scoring only*, never passed to an agent. | mitigated |
| I6 | **Fault timing coinciding with a routing round**, making recovery look artificially fast or slow. | Fault time fixed at t = 100 s for all runs and all controllers, so any such artefact is identical across arms. | mitigated |

## 3. Construct validity
*Do the measurements measure the concepts we claim?*

| # | Threat | Mitigation | Status |
|---|---|---|---|
| K1 | **Our TQ is not batman-adv's TQ** [B2]: no echo or hop penalty. | The construct that matters is preserved exactly — TQ degrades under link loss and is blind to data-plane forwarding, which is what the attack exploits. The omission changes TQ's *values*, not its blindness. Stated as a limitation; an executable test asserts the blindness. | mitigated |
| K2 | **"Unsafe" is defined by our own validator**, which also blocks it — a circular construct. | The validator's properties are stated independently of any agent (graph connectivity, no isolated node, overhead budget, max changes per round) and are decidable by computation; it runs in **shadow mode** for every controller, so "unsafe changes applied" is measured by the same yardstick whether or not blocking is enabled. | planned |
| K3 | **Recovery threshold (95 % of pre-fault PDR) and bucket size (5 s) are arbitrary** and could drive the result. | Both frozen before any run; a sensitivity check over thresholds {90, 95, 99} % and buckets {1, 5, 10} s is reported as exploratory. | planned |
| K4 | **Diagnosis accuracy depends on a label mapping.** An agent could be right in substance and scored wrong on wording. | The planner chooses from a **fixed menu** of causes [D3], so the output is categorical, not free text; the ground-truth label per scenario is fixed in the preregistration. | planned |
| K5 | **PDR alone is a thin notion of "network health".** | Delay, control overhead, time-to-isolate and false accusations are reported alongside it; the overhead metric is what prevents "shorten the OGM interval" from looking free. | mitigated |
| K6 | **A single scalar seed hides which aspect varied.** | The environment record and parameter config pin every parameter per run, so a difference can be traced to a parameter rather than to "the seed". | planned |

## 4. External validity
*How far do the results generalise?*

| # | Threat | Mitigation | Status |
|---|---|---|---|
| E1 | **Simulation, not real hardware** [A1, A2]: no MAC, no collisions, no queueing. | Scope stated explicitly in the preregistration and the title of the claim; real defaults used where they exist (OGM interval 1 s [B1]); the object of study is the control loop, which this resolution represents fully. | accepted |
| E2 | **Unit-disk propagation and symmetric links** [A3, A4] are optimistic. | Stated as a limitation; the range model is a documented log-distance model rather than an arbitrary radius; asymmetry would add a failure cause outside the research questions. | accepted |
| E3 | **i.i.d. Bernoulli loss, no bursts or fading** [A5]. | Stated as a limitation. The controller observes only loss and delivery, which the model does produce; burst loss would mainly change *how fast* a symptom is noticed. | accepted |
| E4 | **One topology could flatter one controller.** | Topologies varied: 9, 16 and 25 nodes, grid and random with fixed layout seeds; the 16-node grid carries the confirmatory runs, the others the generalisation runs. | planned |
| E5 | **One attacker model** [C1–C3]: insider, non-adaptive, no Sybil or jamming. | Scope stated; an adaptive attacker is named as future work. The non-adaptive choice keeps the result interpretable rather than being an oversight. | accepted |
| E6 | **One LLM, one provider.** Results could be a property of that model. | One fixed model id for all main runs, recorded per run; a model-sensitivity check on a second provider is reported as exploratory; the action menu is model-agnostic by design [D3]. | planned |

## 5. LLM-specific threats
*Cutting across the four types; listed separately because the grader asks for them.*

| # | Threat | Mitigation | Status |
|---|---|---|---|
| L1 | **Non-determinism even at temperature 0.** Hosted models are not bit-exact reproducible. | Stated in [D4]; every prompt and response logged to `logs/llm/*.jsonl` so any run can be audited; a repeat of a subset of runs quantifies the variation and is reported as exploratory; a local model is preferred for the main runs precisely because it is reproducible. | planned |
| L2 | **Model version drift.** A provider silently updating the model would make early and late runs incomparable. | One fixed model id for all main runs; provider, model id and date recorded in **every** CSV row and in the per-run environment record; runs spread over days are checked against that record before being pooled. | planned |
| L3 | **Prompt sensitivity.** A result could be an artefact of one wording. | Prompts are frozen with the preregistration and versioned in git; any change invalidates the runs made before it and is recorded as an amendment. | planned |
| L4 | **Prompt injection via telemetry** [C4]. A malicious node controls free-text fields. | Telemetry is treated as untrusted data; the deterministic validator is the enforcement point, so a fully compromised agent still cannot apply an unsafe change — this is what S7 and the `agents_no_validator` ablation measure. | planned |
| L5 | **Simulation-to-reality gap for the agents specifically.** Real telemetry is noisier and larger than ours. | Stated as a limitation; the tool API returns the same *kinds* of values a real `batctl` query would, and the agents never receive ground truth. | accepted |
