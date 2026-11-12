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
