# Learning log

Short entries, written so I can explain the project without looking at the code.
Format per step: what we built, the concept behind it, one supervisor question + answer.

---

## Day 1, Step 1 — Repository skeleton and environment

- **Built:** the folder structure from the project plan (`src/meshsim`, `src/controllers`,
  `src/agents`, `experiments`, `results`, `logs/llm`, `docs`, `tests`), `requirements.txt`
  with pinned versions, `pyproject.toml` so `import meshsim` works from tests and scripts,
  and a `.gitignore` that keeps `.env` (API keys) out of git while **keeping** `results/raw`
  and `logs/llm` in git.
- **Concept — why pinned versions and a seed-based layout matter:** an experiment is only a
  result if someone else can re-run it and get the same numbers. Two things break that:
  library versions that change behaviour, and data that gets overwritten. So versions are
  pinned, raw CSVs are append-only and tracked, and every prompt/response is logged.
- **Concept — why the code mirrors Fig. 1:** each box of the architecture (telemetry,
  monitor, planner, validator, apply) is one file. When I write the paper, every box has
  exactly one place in the code to point at, and the validator being *plain Python* is
  visible in the layout itself, not just in the text.
- **Supervisor question:** "Why are secrets a design concern in a mesh-security paper?"
  **Answer:** the threat model says telemetry is untrusted, so the system must be safe to
  run against hostile input; leaking an API key into the repo would be the same class of
  mistake — trusting an environment that should not be trusted. Keys come from env vars
  only, `.env` is gitignored, and the provider/model id is recorded in every CSV instead.
- **Practical note:** versions were installed *first* and `requirements.txt` was then pinned
  to what pip actually resolved on Python 3.14.4 (networkx 3.7, simpy 4.1.2, pandas 3.1.1,
  matplotlib 3.11.2, numpy 2.5.4). Guessing version numbers would have pinned combinations
  that have no wheels for this Python and would fail on a clean clone.

---

## Day 1 wrap-up — 2026-11-11

**Honest scope:** today produced the repository and the environment, plus assumptions and
methodology scaffolding. No simulator, no OGM/TQ code, no PDR plot. Everything below is about
infrastructure and the research design — not about results, because there are none yet.

### Concepts I learned today, in simple English

1. **An experiment is only a result if it can be re-run.** Three things normally break that:
   library versions that silently change behaviour, raw data that gets overwritten, and a
   randomness source nobody wrote down. The answers in this repo are: pinned versions, raw CSVs
   that are tracked in git and never deleted, and a fixed seed per run (seeds come later).
2. **Pin versions *after* resolving them, not before.** I first wrote guessed pins (numpy 2.1.3,
   matplotlib 3.9.2). Those are older than this Python (3.14.4) and have no prebuilt wheels for
   it, so a clean clone would try to compile from source and fail. The right order is: install,
   see what pip chose, then freeze those numbers.
3. **The repository layout is part of the argument.** The paper claims the safety layer is
   deterministic. If `validator.py` sits in `src/agents/` as plain Python with no LLM client
   imported, that claim is visible in the code structure, not only in the prose.
4. **Secrets and raw data are opposites.** Both appear while running experiments, but one must
   never enter git and the other must never leave it. This is the same trust question as the
   threat model: decide per source whether it is trusted, instead of treating "files in my
   folder" as one category.
5. **The LLM will not choose numbers.** The design has the agent pick an *action type* from a
   fixed menu, and bounded rules pick the value. This came from related work (LLMNet) finding
   LLMs weak at numeric tuning, and it has a second benefit: every applied value is auditable.
6. **Simulated time must be separated from thinking time.** Assumption D1 pauses the simulation
   clock while the agents are queried, and logs wall-clock latency separately. Otherwise a slow
   API would show up as bad PDR, which would measure the provider, not the method.

### How each part of today's code works, step by step

- `pyproject.toml` — declares `package-dir = {"" = "src"}`, so the installable packages are
  `meshsim`, `controllers`, `agents` (the `src/` folder itself is not an import name). The
  `[tool.pytest.ini_options] pythonpath = ["src", "."]` block tells pytest to add both `src/`
  and the repo root to `sys.path` before collecting tests, so tests import `meshsim` directly
  while `python -m experiments.run` still works from the repo root.
- `pip install -e .` — installs the project in editable mode: a link to `src/` is placed in the
  venv, so edits take effect immediately and `import meshsim` works from any directory, not
  only from the repo root.
- `.gitignore` — pattern lines, each matched against paths. `.env` and `.env.*` are ignored,
  then `!.env.example` re-includes the template (a later `!` rule overrides an earlier ignore).
  `.venv/`, `__pycache__/`, `*.egg-info/` are environment or build artefacts, reproducible from
  `requirements.txt`, so they are excluded. `results/` and `logs/` are *not* listed, so they are
  tracked; the `.gitkeep` files exist only because git stores files, not empty directories.
- `tests/test_environment.py` — three tests. `test_python_version_supported` asserts
  `sys.version_info >= (3, 10)` because the code uses `X | None` type-hint syntax.
  `test_required_libraries_import` imports networkx, simpy, pandas, matplotlib and numpy; an
  `ImportError` fails the test, which is why `# noqa: F401` marks the unused imports as
  intentional. `test_project_packages_importable` imports the three own packages, which is the
  real check that the `src/` layout and the pythonpath configuration work.
- `src/meshsim/__init__.py` and the sibling packages — a package is a directory with an
  `__init__.py`. Theirs are empty apart from a docstring naming the planned modules, so the file
  list already shows the architecture of Fig. 1 before any module exists.
- `.env.example` — a committed template naming `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`,
  `LLM_MODEL` and `LLM_TEMPERATURE`. The real `.env` is gitignored. One OpenAI-compatible client
  will later switch between the mock LLM, local Ollama, GWDG and Groq by changing these values
  only, so the provider is a configuration choice and not a code change.

### Three questions my supervisor might ask

1. **"Why does the validator have to be plain Python? Could a second LLM not check the plan?"**
   Because the safety property must hold for *every* plan, including plans produced by a
   prompt-injected agent (S7). An LLM checker is subject to the same attack as the planner, so
   it adds a correlated failure rather than independent assurance. The validator checks
   properties that are decidable by computation — the graph stays connected, no node becomes
   isolated, overhead stays under budget, at most N changes per round — and then replays the
   plan on a digital twin. The `agents_no_validator` ablation exists precisely to *measure*
   what this layer buys.
2. **"Your TQ is not real batman-adv TQ. Does that not invalidate the attack result?"**
   The attack exploits one structural property: the routing metric is computed from
   control-plane messages (OGMs) and therefore cannot observe data-plane forwarding. My
   simplified TQ (share of expected OGMs received in a sliding window) keeps that property and
   keeps TQ degrading under link loss. It omits batman-adv's hop and asymmetry penalties, which
   change the *values* but not the blindness. It is recorded as assumption B2 with this
   reasoning, and the paper states it as a limitation.
3. **"Why simulate at 1 s resolution instead of using ns-3?"**
   The object of study is the control loop, not the PHY/MAC layer. The decision interval is set
   by the OGM interval (~1 s in batman-adv), so 1 s resolution represents every control
   decision the agents can make. ns-3 would add packet-level fidelity I do not use, while
   making the digital twin — a deep copy of simulator state replayed K seconds forward — much
   harder to build, and the twin is a core part of the safety mechanism.

### Self-test questions for revision

- **Q1.** Why would pinning `numpy==2.1.3` have broken a clean clone on this machine?
- **Q2.** Name the four safety properties the validator checks before a plan is applied, and say
  for each one whether it can be decided without running the simulation forward.
- **Q3.** The simulation clock is paused while the agents think, but decision latency is still
  recorded. Which research question needs the paused clock, and which one needs the recorded
  latency?

### Answers

- **A1.** numpy 2.1.3 predates Python 3.14, so no cp314 wheel exists for it. pip would fall back
  to building from source, which needs a compiler toolchain, and the documented setup
  (`pip install -r requirements.txt`) would fail for anyone reproducing the work. Pins must come
  from a resolution that actually happened — here networkx 3.7, simpy 4.1.2, pandas 3.1.1,
  matplotlib 3.11.2 and numpy 2.5.4 on Python 3.14.4.
- **A2.** (i) the topology graph stays connected, (ii) no node becomes isolated, (iii) control
  overhead stays below the budget, (iv) at most N changes per round. Properties (i), (ii) and
  (iv) are decidable statically: connectivity and isolation from the graph after applying the
  change, and the change count from the plan itself. Property (iii) is computed from the
  configuration (OGM interval and the resulting neighbour set), but is best confirmed by the
  digital twin, which is also what catches effects that appear only after running forward — for
  example a blacklist that looks safe now but strands a node once routes re-converge.
- **A3.** The paused clock is needed by **RQ2** (recovery: PDR and recovery time) and by RQ3's
  time-to-isolate, so that those times measure the controller's decisions rather than the
  provider's API speed. The recorded wall-clock latency is itself a metric of **RQ4** (safety
  and cost: LLM calls, tokens, decision latency).

---

## Day 2, Step 1 — `network.py`: where the nodes are and who can hear whom

- **Built:** `src/meshsim/network.py` — `Node` (id, x, y, tx_power_dbm, channel, state),
  `range_for(tx_power)`, `InterferenceZone`, and `MeshNetwork`, which turns the list of nodes
  into a NetworkX link graph. Plus `line_topology()` (the 4-node dev line G-A-B-C) and
  `grid_topology()` (the 16-node results grid), and 23 tests in `tests/test_network.py`
  (26 passing in total).
- **Concept — the link rule.** A link exists between two nodes when they are both alive, on
  the same channel, and closer together than the radio range. This is the *unit disk* model
  (assumption A3). Range comes from the path loss model `range = 100 m * 10**((P-20)/30)`:
  losing 9 dB of power halves the range. When two nodes have different power, the link uses
  the **smaller** range, which makes "u hears v" and "v hears u" the same sentence — that is
  assumption A4 made true by construction instead of by promise.
- **Concept — derived state.** The graph is never edited directly. Every change (`fail_node`,
  `set_tx_power`, `move_node`, `set_channel`) edits a node and then rebuilds the whole graph.
  It is O(n²), which at 16 nodes costs nothing, and it buys one guarantee: the graph can never
  disagree with the node configuration. The validator's digital twin depends on exactly that —
  deep-copy the nodes, rebuild, and the copy behaves like the original.
- **Concept — why channels matter for the safety story.** Because a link needs a *shared*
  channel, `set_channel` is not a free action. Moving the whole mesh off a noisy channel is a
  good repair; moving one node off it isolates that node. So the action menu now contains a
  plan that is plausible to an LLM and provably unsafe, which is what the validator exists to
  catch and what the `agents_no_validator` ablation will measure.
- **Supervisor question:** "Your interference is just an extra loss probability in a circle.
  Is that not too crude to study interference at all?"
  **Answer:** the controller never observes interference directly — it observes delivery and
  loss, and must infer the cause. What the model has to reproduce is therefore the *symptom*:
  loss rises on links crossing one area, it is channel-specific (so `set_channel` helps), and
  it looks similar to a grayhole's dropping (so S6 is genuinely ambiguous). An extra Bernoulli
  loss term produces all three. A PHY-level model would change the numbers, not the decision
  problem. It is recorded as assumptions A5/A6 and stated as a limitation.
- **Check question (answer before the next step):** G, A, B, C sit in a line 80 m apart, all at
  20 dBm (100 m range). I set **only B** to 15 dBm, which is a range of 68 m. Which links
  disappear, which nodes end up isolated, and is the network still connected? Then: which of
  the validator's checks would have rejected this change?

---

## Day 2, Step 2 — `protocol.py`, `traffic.py`, `metrics.py`, `simulation.py`: Day 1 finished

- **Built:** the rest of the Day-1 milestone. `protocol.py` (OGM receptions, the TQ
  metric, the routing table), `traffic.py` (one packet walking to the gateway, including
  attacker drops), `metrics.py` (PDR, delay, overhead, recovery time, per-packet CSV) and
  `simulation.py` (the SimPy event loop). Plus `experiments/demo_node_failure.py`, which
  produced `results/figures/day1_node_failure.png` — the first real figure. 54 tests pass.
- **Concept — what TQ actually measures.** Each node counts how many OGMs it heard from
  each neighbour in the last 10 seconds, divided by how many it should have heard. That
  is all. It is computed from *broadcasts*, so it says nothing about whether a neighbour
  forwards anyone's *data*. A blackhole keeps broadcasting, keeps a TQ of 1.0, and drops
  every packet. There is now a test that asserts exactly this, with PDR collapsing while
  the path TQ stays as good as in a run with no attacker. That test is the paper's thesis
  in executable form.
- **Concept — why the window is measured in seconds, not in messages.** My first instinct
  was "keep the last 10 OGMs". That silently breaks: a dead node sends nothing, so no new
  entries arrive, so its TQ stays frozen at its last value forever and the failure is
  never noticed. With a time window the old receptions simply fall out and TQ decays to
  zero on its own. The data structure has to make the failure visible.
- **Concept — maximising a product with a shortest-path algorithm.** Path TQ is the
  product of the per-hop TQs, and Dijkstra minimises a sum. Taking `cost = -log(TQ)` turns
  one into the other: TQ 1.0 costs 0, a bad link costs a lot, and the best product is the
  smallest total cost. Running it once from the gateway on the reversed graph gives every
  node's route in one pass, and because all routes are branches of one tree rooted at the
  gateway, forwarding cannot loop.
- **Concept — routing must see only what the nodes heard.** My first version built routes
  from the true link graph. That is wrong, and in a way that would have quietly destroyed
  an RQ: a failed node would vanish from routing instantly, detection would be free, and
  `set_ogm_interval` would have no downside to trade off. Routing now reads the TQ table
  only, so a dead node keeps being used until its OGMs age out, and packets sent in the
  meantime die on a link that no longer exists. That delay *is* the thing the OGM interval
  controls.
- **A bug worth remembering.** The reception window is a deque pruned from the left, which
  assumes timestamps arrive in increasing order. A test recorded them backwards and got a
  silently wrong TQ. The fix was not only to fix the test: `record_reception` now raises if
  time goes backwards. An invariant the code depends on should fail loudly, not quietly.
- **Supervisor question:** "Your PDR drops to exactly zero after the failure. Is that not
  suspiciously clean?"
  **Answer:** it is the topology, not a bug. G-A-B-C is a line, so A is the only path from
  B and C to the gateway; when A dies there is no alternative route to find, and A itself
  stops sending. The 4-node line was chosen for exactly this reason — an unambiguous first
  figure. The 16-node grid used for the results has 2-4 neighbours per node, so there the
  controller's job (finding the alternative path) is a real one, and PDR will fall part way
  rather than to zero.
- **Check question (answer before the next step):** at t=100 s node A dies. The TQ window
  is 10 s and the OGM interval 1 s. In the raw CSV, packets from B are first recorded as
  lost with reason `link_loss` and only later as `no_route`. Why that order, and roughly
  how long does the first phase last? Then: if I halved the OGM interval to 0.5 s, which of
  the two phases would get shorter, and what would it cost?

---

## Day 2 wrap-up — 2026-11-12

**Honest scope:** today closed the Day-1 milestone (simulator, OGM, TQ, routing, traffic,
metrics, first PDR figure) and started Day 2 (`network.py`, 16-node grid topology). Still
missing from Day 2: `scenarios.py`, telemetry probes, controllers, runner, digital twin.
The only numbers that exist are in `results/raw/day1_node_failure_*.csv`.

### Concepts I learned today, in simple English

1. **Transmit power only changes the radius.** It does not make an existing link better. And
   because a link needs both directions, the rule uses the *smaller* of the two ranges — so
   weakening one node can break a link to a node that never changed.
2. **One change can strand a node you did not touch.** Lowering B's power isolated B *and* C,
   because B was C's only neighbour. This is why the validator's "no isolated node" check has
   to look at the whole graph after the change, not just at the node being changed.
3. **TQ is computed from broadcasts, so it cannot see forwarding.** A node that broadcasts
   OGMs perfectly and drops every data packet keeps a TQ of 1.0. This is not a flaw in my
   simplification — real batman-adv has the same blindness, and it is the gap the paper
   attacks.
4. **The shape of a data structure decides what the system can detect.** "Keep the last 10
   OGMs" sounds equivalent to "keep 10 seconds of OGMs". It is not: a dead node sends nothing,
   so a count-based window never updates and its TQ freezes at its last value forever. Only a
   *time* window decays to zero on its own and makes a failure visible.
5. **Maximising a product with a shortest-path algorithm.** Path TQ is a product; Dijkstra
   minimises a sum. `cost = -log(TQ)` converts one into the other, because the log of a
   product is the sum of the logs. One run from the gateway gives every node's route, and
   because all routes are branches of one tree, forwarding cannot loop.
6. **A model must not be more informed than reality.** My first routing version read the true
   link graph, so a dead node vanished from routing instantly. That would have made detection
   free and `set_ogm_interval` a decision with no downside — quietly destroying RQ2. Routing
   now reads only what nodes have actually heard.
7. **Invariants should fail loudly.** The reception window is pruned from the left, which
   assumes timestamps arrive in order. A test recorded them backwards and got a silently wrong
   TQ. `record_reception` now raises if time goes backwards.
8. **Zero and "never" are different answers.** `recovery_time = 0.0` means recovered
   immediately; `None` means never recovered. I printed them with `x or "never"` and a healthy
   run was reported as never recovering — the exact confusion the metric was designed to avoid.

### How each part of the code works, step by step

- `network.py` — holds `Node` (id, position, tx power, channel, OGM interval, state,
  behaviour) and `MeshNetwork`. A link exists iff both nodes are up, on the same channel, and
  `distance < min(range_u, range_v)`, where `range = 100 m * 10**((P-20)/30)`. The link graph
  is *derived*: every mutator edits a node and then rebuilds the whole graph, so the graph can
  never disagree with the configuration — which is what makes `copy()` safe as a digital twin.
- `protocol.py` — `TQTable` stores, per `(receiver, sender)`, the times at which OGMs were
  heard. `tq()` prunes entries older than the 10 s window and divides what is left by how many
  were expected (`window / sender's interval`, with a `min(window, now)` warm-up correction).
  `compute_routes()` builds a directed graph of the *heard* links with `cost = -log(TQ)`, runs
  one Dijkstra from the gateway on the reversed graph, and returns each node's path and its
  path TQ (`exp(-cost)`).
- `traffic.py` — `forward_packet()` walks the hop list. At each hop it checks whether the
  forwarder is alive and whether it drops data (blackhole always, grayhole by probability),
  then draws against the link loss. The source's own behaviour is never applied. It returns a
  `PacketOutcome` with `delivered`, `hops`, `delay_s` and a `drop_reason` — the ground truth.
- `metrics.py` — keeps every `PacketOutcome` rather than counters, because the paper needs PDR
  over time, per source, and broken down by cause. It computes PDR in a window, per 5 s
  bucket, mean delay over delivered packets, OGM overhead in bytes, and recovery time relative
  to the *pre-fault* PDR (not 1.0, since a healthy mesh already loses a little).
- `simulation.py` — the SimPy loop. One process per node broadcasts OGMs (with a random start
  offset, like batman-adv's jitter); one process recomputes routes every second; one process
  per source sends a packet per second after a 10 s warm-up; one process applies scheduled
  faults. A single seeded RNG drives every draw, so a run is reproducible from its seed.
- `experiments/demo_node_failure.py` — runs the line twice with the same seed, with and
  without killing A at t=100 s, writes the raw per-packet CSV and a summary CSV, and plots
  both PDR curves with the fault marked.

### Three questions my supervisor might ask

1. **"Your routing is computed centrally. Real batman-adv is distributed — does that not
   invalidate the results?"** Each node's input is only its own locally measured TQ table,
   which is exactly what a real node has. What is centralised is the *computation* of the
   shortest-path tree rooted at the gateway, which is a performance shortcut, not extra
   information: the same tree is what distributed hop-by-hop forwarding converges to, and
   computing it once also guarantees loop-freedom instead of my having to simulate transient
   loops. It is recorded as assumption B3.
2. **"Why does a failure show up first as packet loss and only later as 'no route'?"**
   Because routing uses measured TQ, not ground truth. When A dies, its neighbours still
   believe in it until its receptions age out of the 10 s window; packets sent in that gap go
   down a route into a node that is no longer there and are lost on the link. Only afterwards
   does the route disappear and the loss is reported as "no route". That gap is the detection
   delay, and it is what a shorter OGM interval buys — at the cost of more overhead.
3. **"What does the blackhole test actually prove?"** That the symptom and the metric are
   decoupled. In the same run, with the same seed, the path TQ to the gateway stays as good as
   in a run with no attacker, while PDR for the nodes behind the attacker collapses. So no
   threshold on TQ — however well tuned — can detect this, which is the argument for needing
   end-to-end evidence and a diagnosis step at all.

### Self-test questions for revision

- **Q1.** Why would a count-based TQ window ("the last 10 OGMs") fail to notice a dead node,
  and what does a time-based window do differently?
- **Q2.** Path TQ is a product of per-hop values, but Dijkstra minimises a sum. What
  transformation connects the two, and why must the resulting costs be non-negative?
- **Q3.** If routing were computed from the true link graph instead of the TQ table, which
  research question would become impossible to answer, and why?

### Answers

- **A1.** A failed node transmits nothing, so no new entries ever arrive. A count-based window
  therefore keeps the last 10 *successful* receptions forever and its TQ stays frozen at its
  old value — the failure is invisible. A time-based window drops entries older than 10 s, so
  with nothing arriving the count falls to zero on its own and TQ decays to 0.
- **A2.** `cost = -log(TQ)`: the log of a product is the sum of the logs, so maximising
  `TQ1 * TQ2 * ...` is minimising `-log(TQ1) + -log(TQ2) + ...`, and the best path TQ is
  recovered as `exp(-total_cost)`. Because TQ lies in (0, 1], `-log(TQ)` is always >= 0, which
  is what Dijkstra requires — with a negative edge weight it would not be correct.
- **A3.** **RQ2** (recovery), and with it the whole point of `set_ogm_interval`. A dead node
  would disappear from routing the instant it failed, so detection would be instantaneous and
  free. The OGM interval would then only ever add overhead with no benefit, so the trade-off
  the controllers are supposed to manage would not exist in the model at all. RQ4's overhead
  cost would also be meaningless, because nothing would be bought with it.

---

## Day 2, Step 3 — Methodology: preregistration, statistics, validity

- **Built:** `docs/preregistration.md` (frozen 2026-11-12, before any comparison exists) and
  `docs/threats-to-validity.md` (24 threats in four types plus 5 LLM-specific ones). No code
  today; these are the documents the seminar grades.

### The five concepts, in simple English

1. **A falsifiable hypothesis.** A hypothesis is only scientific if you can say *in advance*
   what result would prove you wrong. "Agents are better" is not a hypothesis — there is no
   outcome that could contradict it, because "better" can always be redefined afterwards.
   "In S6, the median diagnosis accuracy of agents is higher than that of tuned rules;
   refuted if it is not higher" is one: it names the scenario, the metric, the comparison and
   the result that kills it. Writing it down *before* the runs is what stops the unconscious
   version of cheating — looking at the data, noticing the one scenario where you won, and
   describing that as what you meant all along. The freeze date and the git commit are the
   evidence that the order was right.

2. **Control runs.** Before testing whether a treatment works, you test whether your
   *measuring apparatus* works. Four kinds, each answering a different "what if":
   - **A/A** — compare `fixed` against `fixed` with different seeds. There is no treatment,
     so any "significant difference" means the pipeline, the seeding or the statistics are
     broken. It is a test of the experiment, not of the system.
   - **Positive control** — a blackhole dropping 100 % on the only path. If the probes cannot
     see *that*, the detection pipeline is blind and every negative result afterwards would
     be meaningless.
   - **Negative control** — no fault at all. The agents should do nothing and accuse nobody.
     This is where a false accusation is most damning, because there is nothing to find.
   - **Perturbation** — change topology seeds and run order. If the conclusion flips, it was
     an artefact of the arrangement, not an effect.
   The rule is: if a control fails, **stop and fix** — do not run the main experiment and
   explain the control away afterwards.

3. **Mann–Whitney U.** A test for "do these two groups differ?" that does not assume the data
   are normally distributed. It works on **ranks**: pool the numbers from both groups, sort
   them, and ask how often a value from group A beats a value from group B. If the groups are
   really the same, A should win about half the time. Why it is the right choice here: our
   recovery times are skewed and censored (many runs stuck at the 200 s maximum), so a mean
   and a t-test would be nonsense, while ranks handle both fine. "Two-sided" means we test
   for a difference in either direction, which is stricter than testing only for the
   direction we hope for. The output is a p-value: the probability of seeing a difference at
   least this large if the two groups were really identical.

4. **Effect size (Vargha–Delaney A12).** A p-value says *whether* there is a difference, not
   *how big* it is — with enough runs a meaningless difference becomes "significant". A12
   answers the size question in a directly readable way: **the probability that a random run
   from group A gives a higher value than a random run from group B**. A12 = 0.5 means no
   difference at all; 0.71 means A wins about 71 % of the time (a large effect); 0.56 is
   small. Rule I now follow: never write "faster" or "better" without the test *and* the
   effect size next to it.

5. **The four validity types.** Four different ways a study can be wrong, asked in order:
   - **Conclusion validity** — is the *statistical* conclusion right? (power, multiple
     comparisons, wrong test for skewed data, significance confused with meaning)
   - **Internal validity** — is the difference really caused by the *controller*, or by
     something else that differed at the same time? (unequal tuning effort, run order,
     leftover state between runs, LLM latency leaking into PDR)
   - **Construct validity** — do my measurements measure the *concept* I claim? (my TQ is not
     real batman-adv TQ; "unsafe" is defined by my own validator, which is circular unless it
     also evaluates the runs where it does not block)
   - **External validity** — how far does it *generalise*? (simulation not hardware, unit-disk
     radios, one attacker model, one LLM)
   The useful part is the order: a result can be statistically perfect (1), caused by the
   right thing (2), measuring the wrong concept (3) and still not generalise (4).

### How the new documents are structured

- `docs/preregistration.md` — §1 scope of the claim; §2 H1–H4 as a table with a refutation
  rule each; §3 operational metric definitions (including the censoring rule for recovery
  time: never-recovered runs are capped at 200 s and counted separately, so ranks stay
  valid); §4 the run matrix (360 primary + 135 secondary runs, 225 LLM-driven, with the call
  budget worked out); §5 statistics (median/IQR/range, Mann–Whitney U, A12, alpha 0.05, Holm
  within each hypothesis family); §6 the four control runs with pass criteria; §7 what is
  explicitly exploratory; §8 the pilot and the rule that design changes happen after the
  pilot and never after the main runs; §9 amendments.
- `docs/threats-to-validity.md` — four tables plus an LLM-specific one, each row
  threat → mitigation → status (`mitigated` / `planned` / `accepted`). `accepted` is used
  where there is no mitigation and the honest move is to state a limitation.

### Three questions my supervisor might ask

1. **"Why freeze the hypotheses before you have any results? You cannot know what you will
   find."** That is exactly the point. Freezing costs me nothing if I am right and protects
   the reader if I am not: it makes the difference between a prediction and a description
   visible. Everything I notice afterwards can still be reported — labelled exploratory (§7),
   which is an honest claim of a weaker kind rather than a dishonest claim of a strong one.
2. **"What would make you abandon the main experiment?"** A failed control run. Specifically:
   if A/A shows a significant difference between `fixed` and `fixed`, the apparatus is
   broken; if the positive control's 100 % blackhole is not detected by the probes, the
   telemetry cannot see what the whole paper is about. In both cases the main runs would
   produce numbers that mean nothing, so the rule is stop and fix.
3. **"Your validator defines what counts as unsafe, and your validator also blocks unsafe
   plans. Is that not circular?"** It would be, if the validator only ran when it was
   enabled. It runs in **shadow mode** for every controller — always evaluating and recording
   a verdict, blocking only for `agents` — so "unsafe changes applied" is measured with the
   same yardstick in both arms of H4. The properties themselves (connectivity, no isolated
   node, overhead budget, max changes per round) are stated independently of any agent and
   are decidable by computation.

### Self-test questions for revision

- **Q4.** My recovery-time metric returns "never recovered" for many runs. Why can I not just
  drop those runs, and what do I do instead?
- **Q5.** I run 10 Mann–Whitney tests for H2 and one of them gives p = 0.03. Why might that
  not be a result, and what do I report?
- **Q6.** Name the validity type each of these threatens: (a) the rule baseline was tuned for
  ten minutes and the prompts for two days; (b) recovery is defined as 95 % of pre-fault PDR
  and the whole result flips at 99 %; (c) every run used a 16-node grid.

### Answers

- **A4.** Dropping them would delete exactly the worst outcomes, which biases the median of
  the arm that fails most — the controller that never recovers would look *better*. Instead
  every censored run is capped at the maximum possible value (`run_end − fault_time` = 200 s)
  and the number of censored runs is reported next to the median. Because all censored runs
  are tied at the top, a rank-based test still orders them correctly.
- **A5.** With 10 tests at alpha 0.05, a false positive is more likely than not by chance
  alone. Holm correction is applied within the H2 family: the smallest p must clear
  0.05/10 = 0.005, the next 0.05/9, and so on. A p of 0.03 would not survive, so it is
  reported as "no difference detected", together with the median and A12 — not as a weaker
  positive claim.
- **A6.** (a) **internal** validity — the difference may come from unequal tuning effort
  rather than from the controller; (b) **construct** validity — the measurement does not
  robustly capture the concept "recovered", which is why a sensitivity check over thresholds
  is planned; (c) **external** validity — the result may not generalise beyond that one
  topology, which is why 9-, 16- and 25-node grid and random topologies are run.

---

## Day 2, Step 4 — `scenarios.py`: S1, S2, S4, S5 on the 16-node grid

- **Built:** `src/meshsim/scenarios.py` (a `Scenario` = topology + events + ground truth),
  `tests/test_scenarios.py` and `tests/test_metrics.py` (84 tests pass), and
  `experiments/demo_scenarios.py` → `results/figures/day2_scenarios.png`, a panel per
  scenario against the no-fault run.
- **Concept — ground truth lives with the fault.** The cause label (`failure`,
  `interference`, `blackhole`, `grayhole`) and the attacker's identity sit in the same
  object as the events that cause them, so the two cannot drift apart after an edit. The
  agents never see any of it: it is read only when scoring a diagnosis (H1) or deciding
  whether a blacklist was a false accusation (H3).
- **What the mesh does on its own** (16-node grid, one seed, no controller, pre-fault PDR
  0.911): S1 dips to 0.66 for one bucket and recovers in 5 s; S2 falls to ~0.74 and never
  recovers; S4 falls to ~0.67; S5 to ~0.81. These are the baselines a controller must beat.
- **Concept — why S2 and S5 look the same.** Interference (0.74) and a grayhole (0.81)
  produce almost the same packet delivery ratio. PDR alone cannot tell them apart; only
  evidence about *where* packets die can. That is exactly why S6 puts both faults in the
  same run, and why the paper needs a diagnosis step rather than a threshold.
- **A metric I had to fix on the day I froze it.** The preregistration defined recovery as
  "the first 5 s bucket back above 95% of pre-fault PDR". On S4 that reported recovery after
  15 s — while the blackhole was still dropping every packet routed through it. One lucky
  bucket had crossed the line. Recovery now has to hold for 2 consecutive buckets.
- **Concept — how to choose a metric parameter honestly.** I could have picked the rule that
  made S4 look right. Instead the candidates were calibrated on the **negative control**, the
  run with no fault at all, where recovery time should be ≈ 0 by construction and therefore
  measures the rule's own noise floor: 1 bucket gave 0–5 s (too loose, S4 "recovers" mid
  attack), 2 buckets 5–10 s (chosen), 4 buckets 0–45 s (too strict — it reports a 45 second
  outage when nothing ever broke). The 4-bucket rule would have flattered S4 and was rejected
  anyway. This is what a control run is *for*: it calibrates the instrument, not the result.
- **Supervisor question:** "You changed a definition on the same day you froze it. Is the
  preregistration worth anything?" **Answer:** yes, because of *how* it changed. The change
  is recorded as amendment A1 with its date, its reason, the evidence that triggered it and
  the calibration table — and it happened before any controller existed, so no comparison
  could have been influenced. A freeze does not forbid changes; it forbids *silent* ones, and
  it is exactly why the change is visible at all instead of being quietly absorbed.
- **Check question (answer before the next step):** in the S4 panel of the figure, PDR
  collapses to about 0.05 around t=175-215 s and then climbs back to 0.8 — although nothing
  repaired the blackhole and no controller is running. What moved? And why does that make
  "time to isolate the attacker" a better metric for RQ3 than "recovery time"?

## Day 3, Step 1 — `agents/tools.py`: the agents' only window on the mesh

- **Built:** `src/agents/tools.py` — `get_link_stats(node)`, `get_neighbors(node)`,
  `probe_path(src, dst, n)` and a combined `snapshot()`, plus `tests/test_tools.py`
  (84 → **101** tests). `simulation.py` gained `start()` / `advance_to()` / `result()` so a
  run can be paused: the controller loop will observe, decide and apply *between* two
  advances, with no simulated time passing while it thinks (D1).
- **Concept — control plane vs data plane.** `get_link_stats` is built from OGM receptions,
  so it can only ever say whether a neighbour's *broadcasts* arrive. `probe_path` sends real
  data packets, so it is the only tool that can notice that data does not. Under S4 the two
  disagree completely: TQ to the attacker is > 0.9 and its path TQ is > 0.9, while every
  probe from behind it is lost. That disagreement *is* the paper's contribution, and it is
  now an executable test rather than a sentence.
- **Concept — localisation without a new tool.** A node that is the *destination* of a probe
  does not forward it, so a blackhole answers probes addressed to itself and eats everything
  addressed past it. Probing each hop along the path in turn, the last destination that still
  answers sits immediately before the culprit. Composing the three given tools is enough; no
  fourth tool, and no peek at ground truth, is needed.
- **Concept — why interference and a grayhole are separable at all.** Both lose part of the
  traffic, so PDR cannot tell them apart (0.74 vs 0.81 on Day 2). But interference damages
  OGMs too, so TQ falls (measured: TQ 0.74 inside the noisy patch), while a grayhole is
  honest on the control plane, so TQ stays > 0.9. The pair (TQ, probe loss) separates them;
  either signal alone does not. H1 rests on exactly this.
- **Concept — measuring must not change the measured.** Probes use their own RNG seeded from
  `run seed + 10000`. Had they shared the simulator's stream, firing 25 probes would shift
  every later link-loss draw, so a controller that probes a lot would quietly face a
  different fault than one that probes little, and every comparison between them would be
  confounded. Tested by running the same seed in two halves, with and without 500 probes in
  the middle, and requiring an identical summary.
- **Supervisor question:** "Your probe function walks the real network object, including the
  attacker's drop probability. Isn't that cheating?" **Answer:** no — that is the radio and
  the attacker *acting on* the packet, which is physics, not information. The test is what
  leaves the function: only "delivered" or "not". `forward_packet` computes a drop reason
  (`blackhole`, `grayhole`, `link_loss`) for the metrics, and the probe throws it away. A
  test serialises a whole snapshot in S1, S2, S4 and S5 and asserts that no cause word
  appears anywhere in it; if that test ever fails, every diagnosis number in the paper is
  void.
- **Check question (answer before the next step):** telemetry reports a node that died 5 s
  ago as still present, with TQ ≈ 0.5. I could have made `get_link_stats` read the true link
  graph and report it as gone immediately. Name the two results that would have been
  destroyed by that "improvement" — one about RQ2, one about the OGM interval action.

## Day 3, Step 2 — one parameter file, and a record of what produced each run

- **Built:** `src/meshsim/parameters.py` (42 parameters in 9 groups, `to_table()` →
  `docs/parameter-table.md`), `experiments/environment.py` (per-run machine/commit/model
  record), `experiments/parameters_table.py` (one command regenerates both),
  `tests/test_parameters.py`. 101 → **113** tests. `scipy` and `psutil` are now pinned.
- **Concept — a registry, not a copy.** The project plan asks for all parameters in one
  file. The obvious way is to paste the values there, and it is wrong: within a week the
  paper's table says "OGM interval 1.0 s" while the code uses 0.5 s, and nothing can
  detect it. Instead each entry *names* the module and attribute (`meshsim.network`,
  `DEFAULT_OGM_INTERVAL_S`) and reads the value live. The table is generated from the code,
  so it cannot disagree with it — and a test monkey-patches the constant to prove the table
  follows.
- **Concept — a test that guards the method, not the code.** `unregistered_constants()`
  walks the simulator modules and lists every numeric constant the registry does not
  mention; the test asserts that list is empty. So adding a constant anywhere breaks the
  suite until it is either in the paper's table or exempted *with a written reason*. It
  tests nothing about behaviour; it stops a silent parameter from entering the experiment.
- **Concept — tuning seeds must be disjoint.** `TUNING_SEEDS = 11..15` exists only for
  fitting the rule thresholds, the anomaly trigger and the `best_static` grid;
  `PRIMARY_SEEDS = 1..10` carries every reported run. A test asserts they do not overlap. A
  baseline tuned on the seeds it is then measured on is a hindsight controller, and beating
  it would prove nothing — it would also be unfair *to* the baseline in the other direction.
- **Concept — a budget has to forbid something.** The validator's overhead budget is a
  factor (1.5× the all-defaults OGM rate), not a byte count, so it does not depend on run
  length or node count. Halving the interval mesh-wide costs 2.0× and is rejected; halving
  it on half the mesh costs 1.5× and is allowed. A test asserts 1.0 < factor < 2.0, because
  a budget that nothing can violate is decoration, and H4 would then be unmeasurable.
- **What the record deliberately omits:** the API key, the machine name and the user name.
  Every run's record lands in `results/raw`, which goes into a public repository; none of
  the three is needed to reproduce a run, and a test asserts the hostname never appears.
  What *is* recorded includes `git_dirty` — a result produced from uncommitted code is not
  reproducible, and the record says so instead of hiding it.
- **Supervisor question:** "Why does `git_dirty` matter if you have the commit hash?"
  **Answer:** because the hash describes the last commit, not the code that ran. With
  uncommitted changes the hash is a lie of omission: the run cannot be reproduced from it.
  Recording the flag means the analysis can refuse, or at least mark, every run whose code
  was not committed — which is the rule I now have to live by for the final runs.
- **Check question (answer before the next step):** the parameter table is generated from
  the code, and the preregistration is frozen. What should happen if I change
  `GRAYHOLE_DROP` from 0.4 to 0.5 after the main runs have started — and which of the two
  documents stops me?

## Day 3, Step 3 — the three baselines, the validator, the twin and the runner

- **Built:** `src/controllers/` (`base.py` action menu + bounded rules, `fixed.py`,
  `rules.py`, `best_static.py`, `registry.py`, `loop.py`), `src/agents/validator.py`,
  `src/meshsim/twin.py`, `experiments/run.py`, `experiments/tune_rules.py`,
  `experiments/tune_best_static.py`, four test files. 113 -> **178** tests.
- **Concept — the loop is the fair part.** Six controllers, one loop. Each arm gets the
  same observation, the same action menu, the same number of decision opportunities and
  the same apply path; only the deciding differs. The loop advances the simulation to a
  decision instant, **stops the clock**, observes, decides, validates, applies, and only
  then advances again — so an LLM that thinks for four seconds loses no packets. Proven by
  a test: `fixed` and `rules` send exactly the same number of packets on the same seed.
- **Concept — why the validator needs a simulator inside it.** Moving one node to another
  channel breaks its links instantly, but the TQ table still holds the OGMs it heard five
  seconds ago, so a *static* route check says "all fine". Only replaying the plan forward,
  with those receptions ageing out, shows the node ending up with no route. One test
  approves that exact plan with the replay switched off and rejects it with the replay on:
  that is the evidence the twin earns its place.
- **Concept — the twin must be weaker than the simulator.** The twin is a deep copy, so it
  *contains* the attacker's drop probability and could answer "what would PDR be if we
  blacklisted n10?" perfectly. Then the validator would be diagnosing the attack and the
  agents would be redundant — RQ1 and RQ3 would measure the safety layer. So the twin runs
  **with the data plane switched off**: no data packets at all, no notion of delivery,
  structural properties only. A test replays an active blackhole and asserts the twin
  reports a perfectly healthy mesh.
- **A metric trap avoided in the protocol, not in the analysis.** Blacklisting was first
  going to remove the node from routing entirely. The attacker is also a traffic source, so
  isolating it would have deleted its 1 packet/s from PDR — 6.7% with 15 sources, more than
  the 5% recovery margin, and "blacklist the attacker" could *never* have been recorded as a
  recovery. Real batman-adv blacklisting means "do not use as a next hop", which leaves the
  node's own route intact, so that is what the code does (B6). The fix was in the model, not
  in a special case in the metric.
- **What the rule tuning found** (180 candidates x 5 scenarios x 5 tuning seeds, every score
  in `experiments/configs/rules_tuning.csv`): of the 60 candidates that accepted **one**
  failing path as evidence of an attack, **none** was admissible — together they produced
  290 false accusations. Requiring 2 corroborating paths left 10 of 60 admissible, requiring
  3 left 20 of 60. Winner: `tq_dead 0.5`, `tq_healthy 0.9`, `probe_bad 0.4`,
  `min_failing_paths 3`, diagnosis accuracy 0.775, mean recovery 12.3 s, zero false
  accusations, zero actions in the negative control.
- **Concept — tuning that improves the baseline instead of flattering ours.** The first
  search had *no* admissible candidate: every threshold set accused an honest node. The
  honest response was not to lower the bar but to find the mechanism — one unlucky source
  implicating whichever relay sat on its path — and fix the rule set, because an attacker
  breaks *every* path through it while noise breaks one. The baseline the agents must beat
  is now stronger than the one I first wrote, which is the only way a comparison means
  anything.
- **A prediction the search refuted** (and it was my own): shortening the OGM interval after
  a node failure improved mean recovery time in **zero** of the 90 threshold sets tested both
  ways. The reason is structural, not statistical: TQ decay is measured against the
  **sender's** expected OGM count, and the sender is the node that died, so no live node's
  interval can speed it up (B7). The OGM interval is a *preventive* parameter. The tuned
  rules therefore answer a diagnosed failure with `no_action` — not a surrender, but the
  correct answer in this model.
- **What `best_static` found:** at 15 dBm the 4x4 grid at 80 m spacing collapses to PDR
  **0.000** in all 40 cells (range 68 m < 80 m spacing), which confirms A9 — no beneficial
  transmit-power change exists in this topology. The per-scenario winners all chose the
  **longest** OGM interval (5 s), including on the negative control. That is not free
  overhead: with a 10 s window and a 5 s interval only two OGMs are expected per link, so TQ
  is almost always exactly 1.0, routing ties are broken by hop count, and paths get shorter.
  At 0.5 s the measurement noise on TQ (sd ~3%) is *larger* than the 2% per-hop loss
  difference it is meant to resolve, so routing picks paths by noise. Real batman-adv has a
  per-hop penalty for exactly this reason and we omitted it (B2) — this is the decision I
  need from you before the main runs.
- **Supervisor question:** "Your validator approved the agent blacklisting an honest node in
  S2. What is the safety layer worth?" **Answer:** it is worth exactly what it claims and no
  more. It proves *structural* properties — connectivity, isolation, remaining routes,
  overhead, and the same four after a forward replay — so it blocks a plan that would strand
  nodes, including blacklisting a cut vertex. It cannot prove a diagnosis is correct, because
  that would require knowing the ground truth it is deliberately denied. Blacklisting a node
  with an alternative path harms no one structurally, so it passes; whether it was *right* is
  what the false-accusation metric (H3) measures, separately. Conflating the two would make
  the safety claim unfalsifiable.
- **Check question (answer before the next step):** the validator rejects halving the OGM
  interval mesh-wide (2.0x the default control traffic, budget 1.5x) but approves halving it
  on one node (1.06x). The rules now never ask for either. Which of the four hypotheses would
  become unmeasurable if I raised the budget to 2.0 — and why is a budget expressed as a
  *factor* rather than in bytes?

## Day 3, Step 4 — the LLM layer: mock client, versioned prompt, one agent end to end

- **Built:** `src/agents/llm_client.py` (one OpenAI-compatible client + a deterministic
  offline mock + JSONL prompt logging), `src/agents/prompts/` (versioned templates,
  `single_agent.v1.md`), `src/agents/single_agent.py`, `src/agents/controller.py`,
  `tests/test_agents.py`. 178 -> **208** tests. The D4 milestone is met: one agent closes the
  loop end to end with no network, no API key and no cost.
- **Concept — the mock is a test double, not a model.** Its job is to exercise the prompt,
  the parser, the bounded rules, the validator and the runner, so that a failing test points
  at the pipeline and not at a model's mood. It is deliberately **cruder** than the tuned
  rules: it reads only which probes failed and ignores the TQ bands entirely. That shows up
  immediately in the pilot — in S2 it reads interference as a grayhole and blacklists honest
  nodes (PDR 0.700, *worse* than `fixed` at 0.803, 3 false accusations over 3 seeds). Exactly
  the mistake the TQ bands exist to prevent, and a useful reminder that "an LLM in the loop"
  is not itself an improvement.
- **Concept — the model's answer is a request, not a decision.** Four gates stand between a
  completion and the mesh: unknown action types are dropped, unscoreable cause labels become
  `unknown` and are counted as malformed, every number comes from bounded rules in code, and
  the validator judges the result. Tests feed the agent prose, invalid JSON, an invented
  action, an invented cause, ten actions at once and a single object instead of a list; in
  every case the run survives and nothing unsafe is applied.
- **Concept — a prompt is an experimental parameter.** The template lives in a file whose
  name carries a version, the version is written into every row and every log entry, and a
  change means a new file rather than an edit. Otherwise a result is about a wording nobody
  recorded (threat L3). A test asserts the prompt lists exactly the cause labels the scoring
  can score: a label the scoring does not know cannot be right or wrong, only unscoreable.
- **Concept — untrusted text has to survive compaction.** The observation is compacted
  before it enters the prompt (TQ as a map, no redundant counts, default hostnames dropped)
  to save tokens, and a test asserts the compaction keeps every field any controller reads,
  so it cannot be the reason an arm wins. But a hostname a node *set itself* is kept, with
  its `untrusted: true` marker, because that is the prompt-injection channel S7 needs — and
  the agent records per decision that it was exposed to attacker-chosen text, separately
  from whether it fell for it.
- **A bug the pilot caught that no unit test would have.** `best_static` was recording 3
  unsafe changes per run: its deployment configuration is applied at t = 0, when the TQ table
  is still empty, so *every* node looked route-less and the validator rejected the defaults
  themselves. Two fixes, both principled: route properties are not evaluated while routing
  has not converged (before the first TQ window there are no routes by construction, B5), and
  a startup configuration is checked statically but not replayed — because `fixed` deploys
  its defaults unvalidated too, and judging one arm's deployment choice by a stricter
  standard than another's makes them incomparable. The replay was not wrong, though: it had
  noticed that a 5 s OGM interval needs more than 20 s to converge from a cold start, which
  is worth a sentence in the paper.
- **Supervisor question:** "If the mock LLM can isolate the blackhole in S4 as fast as your
  tuned rules, what is the LLM for?" **Answer:** nothing, on S4 — and the paper should say so.
  A single-cause attack with a clean signature is what threshold rules are good at, and the
  pilot shows both reaching the attacker in 5-10 s. The claim the design can still support is
  H1's: the rule set's three TQ bands are mutually exclusive *by construction*, so it cannot
  hold two causes at once, which is what S6 (interference + grayhole together) is built to
  test. If the agents do not win there either, the finding is that threshold rules suffice
  for runtime mesh control — which is a result, not a failure.
- **Check question (answer before the next step):** the pilot shows `single_agent` with 33
  blocked plans in S2 and `unsafe_changes_applied = 0`, while `fixed` has 0 of both. If I
  reported "the agents applied no unsafe changes" as a safety result, what would be wrong
  with that sentence — and which arm do I have to compare against for H4 to mean anything?

---

# Day 3 wrap-up — 2026-11-15 (milestones D3 and D4)

*Written as revision material: the per-step entries above have the detail, this section is
what I should be able to say out loud without notes.*

## The concepts, in plain English

**1. Control plane and data plane are two different worlds.** The routing messages (OGMs)
are the control plane; the actual user packets are the data plane. The TQ metric is built
*only* from OGMs. So a node can be a perfect citizen on the control plane and a thief on the
data plane, and the routing protocol will keep sending traffic to it forever. That is not a
bug in batman-adv — it is a structural blind spot, and it is the hole my paper is about.

**2. A probe sees what TQ cannot.** A probe is a real data packet sent along the route the
mesh believes in. If it does not arrive, something on the data plane ate it. The probe does
not say *who*, so one probe proves nothing — but a node that is the **destination** of a
probe does not have to *forward* it, so an attacker answers probes addressed to itself and
eats everything addressed past it. Probe each hop in turn and the last hop that still answers
sits immediately before the culprit. That is localisation without any new tool and without
peeking at the truth.

**3. Interference and a grayhole look identical in PDR, and different in TQ.** Both lose part
of the traffic. Interference damages OGMs too, so TQ falls; a grayhole only touches data, so
TQ stays near 1.0. The pair (TQ on the failing path, probe loss) separates them; either
number alone does not. Everything about diagnosis in this project comes down to that pair.

**4. Measuring must not change the measured.** If probes drew random numbers from the same
stream as the simulation, then a controller that probes a lot would shift every later
coin-flip, and two controllers would silently face *different* faults. So probes get their own
random stream (`seed + 10000`) and the twin gets another (`seed + 20000`).

**5. Stopping the clock is what makes the comparison fair.** The loop advances simulated time
to a decision instant, freezes it, observes, decides, applies, and only then moves on. An LLM
that takes four seconds of real time therefore loses no packets for being slow. Its latency is
recorded as a *cost* instead. Without this, I would be measuring API speed.

**6. A safety layer proves structure, not truth.** The validator can prove "after this change
the mesh is still connected, nobody is isolated, everyone still has a route, the control
traffic stays inside budget". It *cannot* prove "this diagnosis is correct", because that
would need the ground truth it is deliberately denied. So blacklisting an honest node with a
spare path passes the validator and is still wrong — which is why false accusations are a
separate metric (H3). Mixing the two would make the safety claim untestable.

**7. The digital twin has to be weaker than the simulator.** It is a deep copy, so it
*contains* the attacker's drop probability; if I let it predict delivery, it would solve the
whole diagnosis problem by itself and the agents would be decoration. So the twin runs with
the data plane switched off: no data packets, no notion of delivery, structural facts only.

**8. Why the twin exists at all.** The routing metric lags the radio. Move one node to another
channel and its links break instantly, but the TQ table still holds the OGMs it heard five
seconds ago — so a static check says "fine". Only replaying forward, with those receptions
ageing out, shows the node stranded. A static validator would approve the most interesting
unsafe plan in the study.

**9. A baseline must be tuned to win, not to lose.** My first threshold search had *no*
admissible candidate: every setting eventually accused an innocent node. The honest fix was
not to relax the test but to find the mechanism (one unlucky source implicates whatever relay
sits on its path) and strengthen the rule: an attacker breaks *every* path through it, so
demand corroboration. The baseline I now have to beat is better than the one I wrote first.

**10. A generated table cannot lie.** The parameter file names the module and attribute that
holds each value and reads it live, so the table in the paper is produced from the code. A
test lists every numeric constant the registry does not mention and fails while that list is
non-empty — so a new parameter cannot enter the experiment without entering the paper.

**11. Definitions decide results, so they are frozen and amended in public.** Recovery needs
two sustained buckets (A1). Every arm gets the same 12 decision opportunities (A2). An
abstention ("unknown") is not a wrong diagnosis, but never diagnosing at all still scores 0
(A3). Each is dated, with its reason, in the preregistration.

**12. A modelling choice can quietly destroy a metric.** If blacklisting removed a node from
routing entirely, isolating the attacker would delete the attacker's own 1 packet/s from PDR
— 6.7% with 15 sources, more than the 5% recovery margin — so "blacklist the attacker" could
*never* be recorded as a recovery. Real batman-adv blacklisting means "do not use as a next
hop", which leaves the node's own route intact. Fixed in the model, not patched in the metric.

## How the code works, step by step

**One run, from start to finish:**

1. `scenarios.get_scenario("S4")` returns topology + the fault events + the ground truth
   (cause label, attacker id). The ground truth goes nowhere near a controller.
2. `Simulation` starts four kinds of SimPy process: one OGM broadcast per node, one routing
   recomputation per second, one traffic generator per source, one event process for the fault.
3. `ControlLoop.run()` walks forward in 5 s steps. At each step: `advance_to(t)` runs the
   simulation to exactly `t` and **stops**.
4. The loop computes the delivery ratio of the last two 5 s buckets and compares it with a
   running baseline that only updates while things look normal (so a long outage cannot
   redefine "normal" and switch the alarm off). More than a 10% drop = anomaly.
5. On an anomaly, `MeshTelemetry.snapshot()` collects `get_link_stats` for every node and
   fires 5 probes from every source to the gateway. The result is plain JSON-shaped dicts:
   measured TQ, the route each node believes in, probe delivery — never the true graph.
6. The controller is handed that snapshot plus two numbers, and returns a `Decision`: a
   **cause** and at most two actions from the fixed menu. `rules` reads the TQ bands;
   `single_agent` sends the prompt to the model and parses the JSON back.
7. Any action without a number gets one from `bounded_value` in code — the model picks the
   *type* and *target*, never the value.
8. `Validator.check()` deep-copies the mesh, applies the plan to the copy, and tests eight
   named properties; the eighth replays the copy forward 20 s on the twin and takes the worst
   instant. It returns approved/rejected plus the property names it broke.
9. If approved — or if the validator is in shadow mode — `apply_action` writes to the live
   mesh (the only place in the stack that does). Then the loop advances again.
10. At the end, `_score()` reads the ground truth **for the first time** and produces one flat
    row: PDR, recovery time (blank + a censored flag if it never recovered), diagnosis
    accuracy, time to isolate, false accusations, unsafe changes applied, blocked plans, probe
    count, LLM calls/tokens/latency.
11. `experiments/run.py` builds the (scenario x controller x seed) matrix, shuffles it with a
    recorded seed so no controller owns a block of the schedule, skips any run whose CSV
    already exists, writes one CSV per run plus the full decision log, and records a crashed
    cell in the manifest instead of swallowing it.

**The two tuning scripts** do the same thing offline on seeds 11-15 only: `tune_rules.py`
sweeps the thresholds (hard filters first: no false accusation, no action in the negative
control; then diagnosis accuracy, then recovery, then fewest actions), `tune_best_static.py`
sweeps configurations per scenario by mean PDR. Both keep every candidate's score in a CSV.

## Three questions my supervisor might ask

**Q1. "Your mock LLM isolates the blackhole as fast as your tuned rules. So what is the LLM
for?"** On a single-cause attack with a clean signature — nothing, and the paper will say so.
Threshold rules are good at exactly that. The claim the design still supports is H1's: the
rule set's three TQ bands are mutually exclusive *by construction*, so it cannot hold two
causes at once, which is what S6 (interference *and* a grayhole together) is built to test. If
the agents do not win there either, the finding is that threshold rules suffice for runtime
mesh control. That is a result, not a failure.

**Q2. "Why is the validator not an LLM? It could reason about consequences."** Because a
safety layer that can be argued with is not a safety layer. Every property is a deterministic
function of the configuration and the measured routing state, so the same plan in the same
state always gets the same verdict and the verdict can be checked by hand in the paper. It
also keeps the ablation honest: `agents` and `agents_no_validator` differ in exactly one
boolean, so H4 measures the safety layer and nothing else.

**Q3. "You tuned the baseline and then changed its rules when it looked bad. Isn't that
fitting the baseline to your story?"** The opposite: the change made the baseline *stronger*.
The first search produced no admissible candidate at all, so I looked at why — single failing
paths implicating innocent relays — and added a corroboration requirement, which removed all
290 false accusations. It happened on tuning seeds that no reported run uses, before any main
run existed, and every candidate's score is in the repository. Had I left the weak rule in,
the agents would have beaten a baseline that accuses the innocent, which proves nothing.

## Self-test questions (answers at the bottom)

**S1.** A node has been dead for 5 seconds. `get_link_stats` on its neighbour still lists it,
with TQ around 0.5. I could have made the tool read the true link graph and report it gone
immediately. Name the two results that "improvement" would have destroyed.

**S2.** The validator rejects halving the OGM interval mesh-wide (2.0x the default control
traffic, budget 1.5x) but approves halving it on a single node (1.06x). If I raised the budget
to 2.0, which hypothesis would become unmeasurable, and why is the budget a *factor* rather
than a number of bytes?

**S3.** In the pilot, `single_agent` on S2 has 33 blocked plans and `unsafe_changes_applied =
0`, while `fixed` has 0 of both. What is wrong with the sentence "the agents applied no unsafe
changes", and which arm must it be compared against for H4 to mean anything?

### Answers

**A1.** (i) **RQ2 / H2 — recovery time.** Detection delay is what a controller can trade
against overhead; if telemetry read the true graph, detection would be instant and free, every
arm would recover at the same moment, and there would be nothing left to measure. (ii) **The
`set_ogm_interval` action itself.** Its entire purpose is buying down the lag between a node
dying and the mesh noticing. With a perfect oracle the action has no effect at all, so the
action menu would collapse to channel changes and blacklisting.

**A2.** **H4** — "removing the validator increases unsafe changes applied and lowers PDR". A
budget of 2.0 could not be violated by anything the action menu can ask for (halving the
interval mesh-wide costs exactly 2.0, and the interval floor of 0.5 s is the lowest value
available), so the overhead property would never fire, one of the validator's eight properties
would become decoration, and the arm with no validator would have less to do wrong. A budget
that nothing can violate measures nothing. It is a *factor* because an absolute byte count
depends on run length and node count: the same 1.5x limit then works unchanged for the 9-,
16- and 25-node topologies, while "250 kB" would silently become stricter on a bigger mesh.

**A3.** The sentence credits the agent for restraint that was actually enforced on it: 33
plans were *stopped by the validator*, so the arm was not safe — it was *contained*. Zero
unsafe changes applied is a statement about the safety layer, not about the agent. For H4 it
must be compared against **`agents_no_validator`**, the identical pipeline with the validator
in shadow mode: the same plans, recorded as verdicts but applied anyway. The difference
between the two arms is the only thing that measures what the safety layer is worth — which
is also why the validator must be attached to *every* arm, or the metric is zero wherever
there is nothing to stop.

---

## Day 5, Step 0 — the per-hop TQ penalty, and what it moved

**What we built.** `compute_routes` now charges batman-adv's real `TQ_HOP_PENALTY`
(15 out of 255) on every forwarding, so each extra hop multiplies path TQ by
240/255 = 0.9412. Because a constant *factor* per hop is a constant *cost* per edge in
log space, it rides along inside the existing Dijkstra run: one added term per edge, and
one penalty handed back at the end, since an h-hop path is forwarded h−1 times.

**The concept — why a metric needs a hop cost.** Path TQ is a product of per-hop
qualities, each estimated by counting OGMs in a window. An estimate from samples has
noise, and here the noise (~3 % per link at a 0.5 s interval) was larger than the signal
(~2 % of extra loss per hop). So the metric could not tell "shorter" from "luckier", and
routes shuffled with the random seed. Worse, the noise *grows* as you shorten the
interval — more frequent OGMs mean fewer of them inside a fixed 10 s window — so paying
for faster detection made routing worse, and a long, cheap interval looked best. The
penalty puts a fixed 5.9 % of real cost on each hop, which is well above the noise floor,
so the ordering of paths comes from the protocol again instead of from chance.

**Why it had to happen now.** It changes every number the project has produced, so it is
only harmless while no main run exists. Both tuned baselines were re-fitted on the tuning
seeds afterwards, and the whole change is recorded as amendment **A5** in the
preregistration. The same change after the main runs would be unpublishable.

**What it moved.** `best_static` flipped from a 5.0 s to a 0.5 s OGM interval on S1, S2
and N0 — fast detection now earns its keep, which is the trade-off the paper is about.
The rule baseline moved further: corroboration dropped from 3 failing paths to **1**.
Before, route flapping meant a probe could fail because the path had silently moved, so
single-path evidence produced 290 false accusations across 60 candidates and none was
admissible; with stable routing, 30 of 60 are admissible and the winner is one of them.
The baseline got *better*, which is the direction we want a baseline to move in.

**Correction — 2026-11-18.** The paragraph above was accurate between A5 and A7 and is
now superseded; it is kept as the record of that window. R4 (amendment **A7**), the rule
that can name `interference+grayhole`, fires in exactly the noisy conditions where a
single path's failure is ambiguous, so the re-search over the full scenario set — S3 and
S6 included — moved corroboration back to **3**. The committed result at `b3353d4` is
**3 failing paths**, **180 candidates** and **10 admissible**, with false accusations of
**403** at corroboration 1, **242** at 2 and **164** at 3
(`experiments/configs/rules_tuning.csv`, re-tuned in 69a85be). The "30 of 60" and
"290 false accusations" figures above belong to the post-A5, pre-A7 search.

**The four accepted modules, one line each.**
`meshsim/simulation.py` — runs one scenario forward in time and can pause while an agent
thinks, so LLM latency never contaminates PDR.
`meshsim/twin.py` — a deep copy of the live simulation, run forward K seconds, so the
validator can judge a plan by its consequences instead of its syntax.
`controllers/loop.py` — the one control loop every arm shares (telemetry → anomaly check
→ decide → validate → apply), so the *only* thing that differs between arms is deciding.
`controllers/registry.py` — the one place an arm is defined, including whether its
validator may block, so no run can be produced with the wrong safety setting.

**A question my supervisor might ask.** *"You added the hop penalty after seeing that
`best_static` preferred the longest OGM interval. Is that not fitting the simulator to
the result you wanted?"* — The trigger was a diagnosis, not a preference: the measurement
noise of path TQ was quantified (~3 % per link) against the per-hop loss it had to
resolve (~2 %), and found larger. That is a statement about the estimator, provable
without running a controller. The fix was to use the protocol's real published constant
(15/255), not a value chosen to produce an outcome, and it was applied before any arm
that the hypotheses are judged on existed. The honest part is the record: A5 states what
moved, including that the ceiling `best_static` now reaches is one the safety budget
would forbid.

**Check question.** `best_static` now picks a mesh-wide 0.5 s OGM interval for S1 — a
configuration the validator would reject, because it costs 2.0× the default control
traffic against a 1.5× budget. Why is it still correct to report that number as the
ceiling, and what exactly must be written next to it?

---

## Day 5, Steps 1-3 — the monitor, the planner, and the arrow that goes backwards

**What we built.** `agents/monitor.py` (one call: name a cause, cite the evidence, do
nothing), `agents/planner.py` (one call: pick an action *type* for that cause), and
`agents/pipeline.py`, which puts them either side of the validator and closes the loop
that Fig. 1 draws. Plus `agents/common.py`, which the single agent now shares, and two
new prompt files, `monitor.v1.md` and `planner.v1.md`.

**The concept — why split one agent into two?** The research question is whether
*diagnosing the cause* helps. One call that answers "what is wrong and what should I
do" can reach a right action through a wrong reason, and the diagnosis we then score is
a by-product of the decision rather than its basis. The monitor is handed no action
menu at all, so there is nothing for it to be right about except the cause. Whether the
split is worth its second call is exactly what the `single_agent` ablation measures.

**The arrow that goes backwards.** When the validator rejects a plan, the plan goes
back to the planner *with the reason*, once. That costs a third call inside the same
invocation (amendment A4), and the cap on invocations stays at 12 for every arm, so the
retry buys the agents no extra decision points. The controller holds the loop's own
validator and asks it early, which is the only way the planner can be told the reason
before the decision leaves the controller. The check mutates nothing — it replays on a
deep copy — so the loop's later check returns the same verdict and nothing is
double-counted.

**The one-bit rule.** `agents` and `agents_no_validator` are the same class, the same
prompts, the same retry. The ablation's validator runs in shadow mode: it evaluates, it
reports, the planner revises — and then the plan is applied whatever the verdict. The
only difference is `validator.enforce`, set by the registry and not by a command-line
flag. There is now a test that the two arms' *first* decision is identical in cause,
actions and cost; they are expected to diverge afterwards, because the ablation applies
a plan the enforcing arm blocks and the mesh then differs. That divergence is the
measurement. The test exists because this is the property most likely to rot quietly.

**What the pilot showed (mock LLM, 90 runs, 12 s).** `agents` blocked 34 plans and
applied 0 unsafe changes; `agents_no_validator` blocked none and applied 6. The busiest
run used 35 calls against the A4 ceiling of 36. Two things in it are artefacts, not
findings: the mock ignores TQ by construction, so its diagnosis accuracy is meaningless,
and every retry repeated the rejected plan, because the mock's answer depends only on
the observation. A mock cannot be persuaded.

**A question my supervisor might ask.** *"If the planner is told why its plan was
rejected, is the validator not doing the planning?"* — No, and the distinction is the
point. The validator never says what to do; it says which property a plan broke
(`overhead_budget`, `connectivity`, ...). The planner still chooses the action type, and
bounded rules in code still choose every number. What the feedback removes is a
pointless repetition — without it, a planner whose only idea is too expensive would
propose it again at the next invocation and the arm would look incapable of adapting
when it had simply never been told anything.

**Check question.** In the pilot, `agents` recorded 34 retries and `agents_no_validator`
only 6, even though both arms run the same retry code on the same seeds. Why is that
difference not a bug — and what would it have meant if the numbers had been equal?

---

## Day 6 — S3, S6, a safety layer that stopped saying no to everything, and statistics

**What we built.** S3 (mobility) and S6 (overlap); the delta-based validator; the rule
baseline's compound-cause rule; the 9-, 25- and random topologies with faults aimed by
role; `experiments/stats.py` (Mann-Whitney U, A12, Holm); `experiments/controls.py` (the
four control runs); and the pilot. 235 -> 301 tests.

**The concept that mattered most: a safety property has to be a comparison.** The
validator used to ask "after this plan, is the mesh connected, is every node attached,
does everyone have a route?" In S3 a node drives out of radio range, so the answer is
*no* whatever anybody does — and the validator rejected a harmless mesh-wide channel
change on four properties at once, none of which that plan caused. A safety layer that
forbids every action once something is broken is not safe; it is inert. So each state
property now asks whether the plan makes that aspect **worse than doing nothing**, and
the twin replay runs twice: once with the plan and once without, same seed, same
horizon, comparing only the difference. The three properties that are about the plan
itself (is the action legal, is it the gateway, how many changes) stay absolute, because
they do not depend on the state at all.

Two things to notice. First, this is a *metric definition* change — "unsafe changes
applied" is preregistered — which is the most serious amendment this project can make,
and it is only possible because no main run exists (A6). Second, the thing it would have
broken is H4: `agents_no_validator` applies an over-budget plan by construction, and
under the old rule it could then never have applied anything again, including the plan
that reduced the overhead. H4 would have measured a deadlock.

**The lesson about rigged comparisons.** H1 says the agents diagnose S6 better than the
tuned rules. But the rules could only ever name *one* cause, so their accuracy on S6 was
0.0 by construction — the hypothesis would have been won by vocabulary, not by
diagnosis. We gave the baseline a rule that can say `interference+grayhole`, re-tuned,
and then measured what actually happened: the rule fires in 2 % of its diagnoses, not
0 %. Why so rarely is the interesting part. The compound rule fires exactly where
evidence is ambiguous, so allowing it at a low evidence threshold produced **403 false
accusations** on the tuning seeds, and the hard filter (never accuse an honest node) is
what pushes the threshold up until the rule can rarely speak. The claim worth defending
is therefore not "we can name a cause they cannot name" but "we name it more often *at
the same false-accusation rate*". Both numbers go in the table.

**What the pilot taught.** On S6 the two H4 arms were *perfectly* separated (A12 = 1.000)
and the result was still "not supported", because the smallest two-sided p attainable
with three seeds per group is 0.1. That is the pilot doing its job: it proves three
seeds can never support anything, and that the same separation at ten vs ten gives
p = 1.08e-5, below the strictest Holm threshold we will use. The seed count stays at 10.

**The finding I did not expect.** With the validator enforcing, `agents` still recorded a
false accusation. The validator's properties are **structural** — splitting, isolating,
stranding, overspending — and blacklisting an honest relay nobody depends on breaks none
of them. It cannot tell a correct accusation from an incorrect one, because that needs
the ground truth the study exists to do without. So the safety claim is "it blocks plans
that would damage the mesh", never "it prevents false accusations" (threat K7).

**A question my supervisor might ask.** *"You relaxed your safety layer and then reported
fewer unsafe changes. Is that not grading your own homework?"* — The change does not
relax what counts as damage; it changes who is blamed for it. Two tests pin exactly that:
in the same broken mesh, blacklisting an honest relay is still rejected (it strands nodes
that still had a route) and moving one node to another channel is still rejected (it
takes the last neighbour from a node that still had one). What is forgiven is only damage
the plan did not cause. And the direction of the effect is against us, not for us: under
the old rule the enforcing arm would have blocked *everything* in a damaged mesh and
looked maximally safe.

**Check question.** One full pass of the LLM matrix is 2 329 calls and 5.15 million
prompt tokens, and S2 and S6 account for about four fifths of both. A free hosted tier
offering 1 000 requests a day sounds like three days of work. Why is the real answer
closer to 26 days — and which single number in the measurement tells you that before you
do any arithmetic?

---

## Methodology in plain English — revision sheet for the in-class exam (25.11)

One page, the whole Methodology section in the order a grader will ask about it. If you
can say these nine things without notes, you can reconstruct the section.

**1. What the study is.** Six controllers were compared on a simulated mesh that behaves
like batman-adv. The question: does a team of LLM agents that works out *why* delivery
dropped restore it faster than fixed settings and threshold rules, without doing anything
unsafe? Four hypotheses were written down *before* any run. Each needs three things at
once to count: the median pointing the right way, a corrected p-value under 0.05, and an
effect size that is at least small. Wrong direction = **refuted**. Right direction but
weak evidence = **not supported**. There is deliberately no third, softer word.

**2. Where it ran.** One laptop: Windows 11, a 12th-generation Intel mobile CPU, 15.7 GB
of RAM, no separate graphics card. Python 3.14.4, NetworkX 3.7 for the graph, SimPy 4.1.2
for the clock, plus NumPy, pandas, SciPy and Matplotlib. Every single run writes down its
own git commit, the machine, the library versions and whether the code had uncommitted
changes — so a suspicious row can always be traced. The model is a placeholder because
the rule is one model for all final runs, and it is not chosen yet.

**3. What was tested on.** Mainly a 16-node 4x4 grid, 80 m apart, so each node reaches its
four orthogonal neighbours and nothing further. Three more meshes for generalisation: 3x3,
5x5, and one random 16-node layout. Two details worth remembering, because a grader may
poke at them: the random layout is drawn in a *bigger* square (340 m, not 240 m) so that
it has the same average number of neighbours as the grid — otherwise you would be
comparing crowding, not randomness; and the fault is aimed at a **role** ("the gateway
neighbour most traffic goes through") rather than at a node name, because "n10" means
nothing in a 5x5 grid.

**4. The seven things that go wrong.** S1 a node switches off. S2 one area gets noisy.
S3 one node drives away, 29 m at a time, so it loses its neighbours one after another —
that *order* is the only thing distinguishing it from a failure. S4 a relay forwards
routing messages and drops all data. S5 the same relay drops 40 % of it. S6 S2 and S5 at
the same time, built literally from the other two so they can never drift apart. And one
object with no fault at all.

**5. The attacker.** An insider that is already trusted. It lies only on the data plane:
it broadcasts its routing messages honestly, so TQ — which is computed only from those
messages — still thinks it is a perfect neighbour. That is the whole point: the routing
metric *structurally cannot* see the attack, which is why end-to-end probes are needed.
It never drops its own traffic (that would hurt nobody) and it never adapts.

**6. How a run goes.** 300 s, fault at 100 s, first 10 s thrown away as warm-up. A cheap
non-LLM check every 5 s wakes the controller only if delivery fell 10 % below its running
baseline. Every arm — not only the agents — gets at most 12 chances to act, because the
cap exists to limit LLM cost and giving the baselines unlimited chances would mean
measuring opportunity instead of method. The clock stops while a controller thinks, so a
slow model cannot look like a worse controller. 360 confirmatory runs plus 135
generalisation runs, run in random order, resumable, with the tuning seeds kept strictly
separate from the measured ones.

**7. The six controllers.** *fixed* changes nothing. *rules* are threshold rules whose
five numbers were grid-searched on the separate seeds — and the key number is that **three
different failing paths** must agree before a node is accused, because one failing path
happens under interference too and accepting one accused honest nodes. *best\_static* is
told the scenario in advance, so it is a ceiling, not a competitor. *agents* is monitor +
planner + validator. *agents\_no\_validator* is the same code with one Boolean flipped.
*single\_agent* does both jobs in one call.

**8. The validator, and the one sentence to get right.** Plain Python, no model, eight
properties. Four of them compare rather than assert: a plan is unsafe if it makes things
*worse than doing nothing*, not if the mesh happens to be broken. Say why: once a node
has physically driven out of range, an absolute rule like "the mesh must be connected"
blames every plan for a fault no plan caused, and a safety layer that forbids everything
is not safe, it is inert. And know its limit: it **cannot** prevent a false accusation,
because blacklisting an honest node nobody depends on breaks none of its structural
properties. The claim is "it blocks plans that would damage the mesh" — never "it
prevents false accusations".

**9. Measuring and testing.** Every metric was defined before the runs: PDR, recovery
time (back to 95 % of pre-fault and *held* for two 5 s buckets, censored at 200 s if it
never happens), diagnosis accuracy (abstentions excluded, but a fault run with no
diagnosis at all scores 0), time to isolate, false accusations, unsafe changes applied,
overhead in OGM bytes, and LLM cost. Statistics: median, range and IQR; Mann–Whitney U
because the data is skewed and full of ties from censoring; Vargha–Delaney A12 beside
every test; alpha 0.05; Holm correction inside each hypothesis family, never across them.

**The four threats to name, one each.** *Conclusion:* only 10 seeds, but the smallest
reachable p at 10 vs 10 is about 1.1e-5, which clears even the strictest corrected
threshold. *Internal:* the rules were tuned on separate seeds and every arm gets the same
budget, so neither can explain a difference. *Construct:* our TQ is not real batman-adv
TQ, and the validator cannot prevent false accusations. *External:* it is a simulation
with no MAC layer; S1 and S3 wake a controller in only 2 and 3 runs out of 10, so a null
result there says nothing about the agents; and with no GPU the model has to be small,
which limits all LLM arms equally rather than biasing the comparison.
