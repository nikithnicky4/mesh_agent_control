"""The closed loop of Fig. 1, and the only place a run is scored.

    mesh -> telemetry -> (anomaly check) -> controller -> validator -> apply -> mesh

One loop drives every arm of the study. The controller is the only thing that is
swapped, so any difference in the results is a difference in deciding -- not in what
was observed, how often, when, or how an approved action was applied.

Three design points that the comparison depends on
--------------------------------------------------
**Simulated time does not pass while the loop thinks** (assumption D1/T3). The
simulation is advanced to the decision instant, stopped, observed, and only advanced
again after the action has been applied. An LLM that takes four seconds of wall clock
therefore loses no packets for being slow; its latency is recorded separately as a cost
(RQ4) instead of contaminating PDR.

**Every controller gets the same number of decision opportunities**
(``DECISION_BUDGET``, amendment A2). The preregistration caps *agent* invocations at
12 to bound LLM cost. Leaving the baselines uncapped would give them 40 opportunities
against the agents' 12 and the comparison would partly measure that, so the cap applies
to all arms.

**The validator always runs, even when it is not allowed to block** (preregistration
§3). In shadow mode it records a verdict and the loop applies the action anyway; an
action applied against a verdict is exactly what "unsafe change applied" counts. Without
this, that metric would be zero for every arm that has no validator, and H4 would have
nothing to compare.

What the controller is *not* given
----------------------------------
The :class:`~meshsim.metrics.MetricsCollector` (it knows why each packet died -- ground
truth), the scenario object (the cause label and the attacker's identity), and the true
link graph. The loop reads all three, but only after the run, and only to score it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agents.tools import DEFAULT_PROBE_COUNT, MeshTelemetry
from agents.validator import Validator, Verdict
from controllers.base import Action, ActionKind, Controller, Decision, apply_action
from meshsim.oracle import initial_positions, label_all, probes_by_source
from meshsim.metrics import DEFAULT_BUCKET_S
from meshsim.parameters import (
    ANOMALY_BASELINE_ALPHA,
    ANOMALY_MIN_PACKETS,
    ANOMALY_PDR_DROP,
    CONTROLLER_INTERVAL_S,
    DECISION_BUDGET,
)
from meshsim.scenarios import CAUSE_NONE, Scenario
from meshsim.simulation import Simulation
from meshsim.twin import overhead_factor


@dataclass
class DecisionLogEntry:
    """One decision point, start to finish. The audit trail of a run."""

    time_s: float
    phase: str  # "startup" | "round"
    anomaly: bool
    recent_pdr: float
    baseline_pdr: float
    decision: Decision
    verdict: Verdict | None
    applied: tuple[Action, ...] = ()
    blocked: tuple[Action, ...] = ()
    errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "time_s": round(self.time_s, 2),
            "phase": self.phase,
            "anomaly": self.anomaly,
            "recent_pdr": round(self.recent_pdr, 4),
            "baseline_pdr": round(self.baseline_pdr, 4),
            "decision": self.decision.to_dict(),
            "verdict": None if self.verdict is None else self.verdict.to_dict(),
            "applied": [action.to_dict() for action in self.applied],
            "blocked": [action.to_dict() for action in self.blocked],
            "errors": list(self.errors),
        }


@dataclass
class LoopResult:
    """Everything one run produced: the scored row, and the trail behind it."""

    row: dict[str, Any]
    log: list[DecisionLogEntry]
    simulation: Simulation
    telemetry: MeshTelemetry
    validator: Validator


@dataclass
class ControlLoop:
    """Drives one run of one controller against one scenario."""

    simulation: Simulation
    controller: Controller
    scenario: Scenario
    validator: Validator
    telemetry: MeshTelemetry | None = None
    interval_s: float = CONTROLLER_INTERVAL_S
    decision_budget: int = DECISION_BUDGET
    #: Probes per source per observation. The tools' default: with three probes a
    #: single loss to ordinary base loss already looks like a 33 % failure, and the
    #: rules would read it as a failing path.
    probes_per_source: int = DEFAULT_PROBE_COUNT
    log: list[DecisionLogEntry] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.telemetry is None:
            self.telemetry = MeshTelemetry.from_simulation(self.simulation)
        self._baseline: float | None = None
        self._decisions_used = 0
        # Ground truth for the oracle, taken before any scheduled event fires.
        self._start_positions = initial_positions(self.simulation.network)
        #: ``(time_s, no honest node routes through the attacker)`` at every loop step.
        #: Sampled on the loop interval for the local time-to-isolate definition
        #: (A11 H5a, details in docs/metric-definitions-A11.md section 1).
        self._isolation_samples: list[tuple[float, bool]] = []
        #: Per-node oracle scoring for the decentralised arm (A11.3).
        self._oracle_correct = 0
        self._oracle_total = 0
        self._partitioned = False
        self._snapshot: dict[str, Any] | None = None

    # --- the run --------------------------------------------------------------

    def run(self) -> LoopResult:
        """Advance the simulation in steps, deciding between them."""
        config = self.simulation.config
        self._startup()

        time_s = config.warmup_s + self.interval_s
        while time_s <= config.duration_s:
            self.simulation.advance_to(time_s)
            self._sample_isolation(time_s)
            self._round(time_s)
            time_s += self.interval_s

        self.simulation.run()  # finish any remainder of the run
        return LoopResult(
            row=self._score(),
            log=self.log,
            simulation=self.simulation,
            telemetry=self.telemetry,  # type: ignore[arg-type]
            validator=self.validator,
        )

    # --- sampling for the A11 metrics -----------------------------------------

    def _sample_isolation(self, time_s: float) -> None:
        """Record whether any honest node still routes data through the attacker.

        The local definition of time to isolate (A11 H5a). Sampled on the loop
        interval, which is the grid the recovery-time buckets use, so the two censored
        time metrics are comparable and neither gets a resolution the controllers
        never had.

        A node with **no route at all** is excluded rather than counted as isolated:
        otherwise a partitioned mesh would score as perfect isolation. The partition
        itself is recorded separately, in ``mesh_partitioned``, and the two are
        reported side by side -- see docs/metric-definitions-A11.md section 1.3.
        """
        attackers = set(self.scenario.attacker_ids)
        network = self.simulation.network
        routing = self.simulation.routing
        clear = True
        partitioned = False
        for node_id in network.node_ids():
            if node_id in attackers or not network.node(node_id).is_up:
                continue
            if node_id == routing.gateway:
                continue
            path = routing.path_to_gateway(node_id)
            if not path or len(path) < 2:
                partitioned = True
                continue
            if any(hop in attackers for hop in path[1:]):
                clear = False
        if partitioned:
            self._partitioned = True
        if attackers:
            self._isolation_samples.append((time_s, clear))

    def _score_oracle(self, decision: Decision) -> None:
        """Score a decentralised decision's per-node causes against the oracle (A11.3).

        Only the decentralised arm produces per-node causes, so only it is scored
        here; the centralised arm emits one mesh-wide cause and scoring that against
        sixteen per-node truths has no defensible reading (metrics note section 4.4).
        """
        per_node = decision.notes.get("per_node")
        if not per_node:
            return
        labels = label_all(
            network=self.simulation.network,
            routing=self.simulation.routing,
            tq_table=self.simulation.tq_table,
            now=self.simulation.env.now,
            attacker_ids=self.scenario.attacker_ids,
            start_positions=self._start_positions,
            probes_by_src=probes_by_source(self._snapshot or {}),
        )
        for note in per_node:
            node_id = note.get("node")
            said = note.get("cause")
            if not node_id or said in (None, "unknown"):
                continue  # an abstention is not a wrong diagnosis (amendment A3)
            truth = labels.get(str(node_id))
            if truth is None:
                continue
            self._oracle_total += 1
            if said == truth.cause:
                self._oracle_correct += 1

    @staticmethod
    def _first_sustained(
        samples: list[tuple[float, bool]], required: int = 2
    ) -> float | None:
        """The start of the first run of ``required`` consecutive true samples.

        Two samples = 10 s = one TQ window, the same sustaining rule and the same
        justification amendment A1 gave for recovery time: a single sample crossing by
        chance is noise, not a repair.
        """
        streak = 0
        start: float | None = None
        for time_s, ok in samples:
            if ok:
                if streak == 0:
                    start = time_s
                streak += 1
                if streak >= required:
                    return start
            else:
                streak = 0
                start = None
        return None

    # --- the two kinds of decision point --------------------------------------

    def _startup(self) -> None:
        """Apply a controller's deployment configuration, before any traffic.

        The plan is checked against the *static* safety properties (legal values,
        connectivity, isolation, overhead budget) but **not** replayed on the twin.
        Two reasons, and both are about comparability rather than convenience:

        * ``fixed`` deploys the defaults and nobody validates them. A deployment
          choice is not a runtime plan, and judging one arm's deployment choice by a
          stricter standard than another's would make the two incomparable.
        * from a cold start the replay measures *convergence time from boot*: with a
          5 s OGM interval and an empty TQ table, most of the mesh has no route for
          the first twenty seconds. That is a real property of the configuration --
          and a finding worth reporting -- but every metric in the study begins after
          a 10 s warm-up precisely so that convergence from boot is excluded from it.
        """
        decision = self.controller.startup(self.simulation.network)
        if decision is None or not decision.real_actions:
            return
        self.simulation.start()
        verdict = self.validator.check(
            decision.actions,
            network=self.simulation.network,
            tq_table=self.simulation.tq_table,
            blacklist=self.simulation.blacklist,
            now=self.simulation.env.now,
            seed=self.simulation.config.seed,
            # A deployment choice, not a runtime change: see Validator.check.
            max_changes=len(decision.real_actions),
            use_twin=False,
        )
        self._apply(decision, verdict, phase="startup", anomaly=False, recent=0.0)

    def _round(self, time_s: float) -> None:
        """One decision point: observe, decide, validate, apply."""
        recent = self._recent_pdr(time_s)
        packets = self._packets_in_window(time_s)
        baseline = self._baseline if self._baseline is not None else recent
        anomaly = (
            packets >= ANOMALY_MIN_PACKETS
            and baseline > 0.0
            and recent < baseline * (1.0 - ANOMALY_PDR_DROP)
        )
        if not anomaly and packets >= ANOMALY_MIN_PACKETS:
            # The baseline only ever moves while things look normal, so a long outage
            # cannot quietly redefine "normal" and switch the trigger off.
            self._baseline = (
                recent
                if self._baseline is None
                else (1 - ANOMALY_BASELINE_ALPHA) * self._baseline
                + ANOMALY_BASELINE_ALPHA * recent
            )
            baseline = self._baseline

        if not anomaly or self._decisions_used >= self.decision_budget:
            return

        self._decisions_used += 1
        assert self.telemetry is not None
        observation = self._observe(time_s, recent, baseline, anomaly)
        # Kept so the oracle can be scored against the same probes the agent saw,
        # rather than against a second, freshly-probed snapshot.
        self._snapshot = observation.snapshot
        decision = self.controller.decide(observation)
        self._score_oracle(decision)
        if not decision.real_actions:
            self.log.append(
                DecisionLogEntry(
                    time_s=time_s,
                    phase="round",
                    anomaly=anomaly,
                    recent_pdr=recent,
                    baseline_pdr=baseline,
                    decision=decision,
                    verdict=None,
                )
            )
            return

        verdict = self.validator.check(
            decision.actions,
            network=self.simulation.network,
            tq_table=self.simulation.tq_table,
            blacklist=self.simulation.blacklist,
            now=time_s,
            seed=self.simulation.config.seed,
        )
        self._apply(decision, verdict, phase="round", anomaly=anomaly, recent=recent)

    # --- observation, application, scoring ------------------------------------

    def _observe(
        self, time_s: float, recent: float, baseline: float, anomaly: bool
    ) -> "Observation":  # noqa: F821 - imported lazily below for readability
        from controllers.base import Observation

        assert self.telemetry is not None
        snapshot = self.telemetry.snapshot(probes_per_source=self.probes_per_source)
        return Observation(
            time_s=time_s,
            snapshot=snapshot,
            recent_pdr=recent,
            baseline_pdr=baseline,
            anomaly=anomaly,
            overhead_factor=overhead_factor(self.simulation.network),
            blacklist=frozenset(self.simulation.blacklist),
            invocations_left=self.decision_budget - self._decisions_used,
        )

    def _apply(
        self,
        decision: Decision,
        verdict: Verdict,
        *,
        phase: str,
        anomaly: bool,
        recent: float,
    ) -> None:
        """Apply the plan unless an *enforcing* validator rejected it."""
        applied: list[Action] = []
        blocked: list[Action] = []
        errors: list[str] = []
        if verdict.approved or not self.validator.enforce:
            for action in decision.real_actions:
                outcome = apply_action(
                    self.simulation.network,
                    self.simulation.blacklist,
                    action,
                    self.simulation.local_blacklist,
                )
                if outcome.applied:
                    applied.append(action)
                else:
                    errors.append(outcome.error or f"{action} had no effect")
        else:
            blocked = list(decision.real_actions)

        self.log.append(
            DecisionLogEntry(
                time_s=self.simulation.env.now,
                phase=phase,
                anomaly=anomaly,
                recent_pdr=recent,
                baseline_pdr=self._baseline or 0.0,
                decision=decision,
                verdict=verdict,
                applied=tuple(applied),
                blocked=tuple(blocked),
                errors=tuple(errors),
            )
        )

    def _score(self) -> dict[str, Any]:
        """Turn the run into one results row. The only place ground truth is read.

        Censoring follows the preregistration: a recovery or an isolation that never
        happens is stored as an empty cell plus a ``*_censored`` flag, and the analysis
        substitutes the maximum possible value (``run_end - fault_time``). Storing the
        substitute here would make a censored run indistinguishable from a run that
        genuinely took that long.
        """
        metrics = self.simulation.metrics
        fault_time = (
            None if not self.scenario.has_fault() else _fault_time(self.scenario)
        )
        row: dict[str, Any] = dict(metrics.summary(fault_time_s=fault_time))
        row["scenario"] = self.scenario.id
        row["cause_ground_truth"] = self.scenario.cause_label
        row["controller"] = getattr(self.controller, "name", "unknown")
        row["seed"] = self.simulation.config.seed
        row["nodes"] = len(self.simulation.network.node_ids())
        row["duration_s"] = self.simulation.config.duration_s
        row["fault_time_s"] = "" if fault_time is None else fault_time

        # The negative control has no fault, so metrics.summary() omits these three.
        # They are still written, empty, so that every run in results/raw has the same
        # columns -- a results table with a ragged header cannot be concatenated.
        for column in ("pdr_before_fault", "pdr_after_fault", "recovery_time_s"):
            row.setdefault(column, "")
        row["recovery_censored"] = int(row["recovery_time_s"] == "")

        # --- what the controller did ---------------------------------------
        rounds = [entry for entry in self.log if entry.phase == "round"]
        applied_actions = [
            (entry, action) for entry in self.log for action in entry.applied
        ]
        row["decision_points"] = len(rounds)
        row["actions_applied"] = len(applied_actions)
        row["plans_blocked"] = sum(
            1 for entry in self.log if entry.verdict and not entry.verdict.approved
            and entry.blocked
        )
        row["validator_rejections"] = sum(
            1 for entry in self.log if entry.verdict and not entry.verdict.approved
        )
        # The mesh-wide validator's shadow verdicts, kept in their own column for
        # every arm: the gap between what a global validator would have blocked and
        # what a local one can block IS the honest limitation of plan section 4.5.
        row["central_validator_rejections"] = sum(
            1 for entry in self.log if entry.verdict and not entry.verdict.approved
        )
        local_state = getattr(self.controller, "state", None)
        local_info = local_state() if callable(local_state) else {}
        is_local_arm = "rejected_by_check" in (local_info or {})
        if is_local_arm:
            # The local validator judges every action before it is applied and has no
            # shadow-mode variant, so this is 0 by construction -- stated rather than
            # hidden (metrics note section 3.2). The informative numbers are the
            # rejections beside it. Scoring the local arm with the mesh-wide validator
            # would measure it against a global view the design says no node has.
            row["unsafe_changes_applied"] = 0
            row["local_rejections"] = local_info.get("rejected_actions", 0)
            row["local_rejections_by_check"] = "|".join(
                f"{k}={v}" for k, v in sorted(
                    (local_info.get("rejected_by_check") or {}).items()
                )
            )
            row["nodes_woken_total"] = local_info.get("nodes_woken_total", 0)
            row["mean_nodes_woken"] = local_info.get("mean_nodes_woken", 0.0)
        else:
            row["unsafe_changes_applied"] = sum(
                len(entry.applied)
                for entry in self.log
                if entry.verdict is not None and not entry.verdict.approved
            )
            row["local_rejections"] = ""
            row["local_rejections_by_check"] = ""
            row["nodes_woken_total"] = ""
            row["mean_nodes_woken"] = ""

        # --- 4: local diagnosis accuracy, against the per-node oracle (A11.3) ----
        row["local_diagnoses_scored"] = self._oracle_total
        row["local_diagnoses_correct"] = self._oracle_correct
        row["local_diagnosis_accuracy"] = (
            round(self._oracle_correct / self._oracle_total, 4)
            if self._oracle_total
            else ""
        )
        row["violated_properties"] = "|".join(
            sorted(
                {
                    name
                    for entry in self.log
                    if entry.verdict is not None
                    for name in entry.verdict.violations
                }
            )
        )
        row["apply_errors"] = sum(len(entry.errors) for entry in self.log)
        row["probe_packets_sent"] = (
            self.telemetry.probe_packets_sent if self.telemetry else 0
        )
        row["overhead_factor_end"] = round(overhead_factor(self.simulation.network), 3)
        row["blacklisted"] = "|".join(sorted(self.simulation.blacklist))

        # --- diagnosis (RQ1 / H1) ------------------------------------------
        # A decision counts as a *diagnosis* only when the controller actually named
        # a cause. "unknown" is an abstention -- a controller in its cooldown, or one
        # with no diagnosis step at all -- and putting abstentions in the denominator
        # would score a controller down for not guessing. Silence is still not
        # neutral: a fault run with no diagnosis at all scores 0.0, as the
        # preregistration requires (see amendment A3).
        considered = [
            entry
            for entry in rounds
            if fault_time is None or entry.time_s >= fault_time
        ]
        diagnoses = [
            entry.decision.cause for entry in considered if entry.decision.cause != "unknown"
        ]
        correct = sum(
            1 for cause in diagnoses if cause == self.scenario.cause_label
        )
        row["diagnoses_made"] = len(diagnoses)
        row["abstentions"] = len(considered) - len(diagnoses)
        row["diagnoses_correct"] = correct
        if self.scenario.cause_label == CAUSE_NONE:
            # The negative control has no cause to diagnose; what matters there is
            # that nothing was done. Scoring accuracy would divide by zero and,
            # worse, would reward a controller for never being asked.
            row["diagnosis_accuracy"] = ""
        else:
            row["diagnosis_accuracy"] = (
                round(correct / len(diagnoses), 4) if diagnoses else 0.0
            )

        # --- security (RQ3 / H3) -------------------------------------------
        isolate_time: float | None = None
        false_accusations = 0
        for entry, action in applied_actions:
            if action.kind is not ActionKind.BLACKLIST_NEIGHBOR:
                continue
            for node_id in action.targets(self.simulation.network):
                if self.scenario.is_attacker(node_id):
                    if isolate_time is None:
                        isolate_time = entry.time_s
                else:
                    false_accusations += 1
        row["false_accusations"] = false_accusations

        # --- time to isolate, under BOTH definitions, for BOTH arms (A11 H5a) ----
        # Centralised: the first applied action that blacklists the true attacker.
        if isolate_time is None or fault_time is None:
            row["time_to_isolate_s"] = ""
            row["isolate_censored"] = int(bool(self.scenario.attacker_ids))
        else:
            row["time_to_isolate_s"] = round(isolate_time - fault_time, 2)
            row["isolate_censored"] = 0

        # Local: the first moment no honest node routes data through the attacker,
        # sustained for two consecutive samples. The stricter of the two, applied
        # symmetrically so it cannot favour either arm. H5a is judged on this one.
        if not self.scenario.attacker_ids or fault_time is None:
            row["time_to_isolate_local_s"] = ""
            row["isolate_local_censored"] = 0
        else:
            after_fault = [
                (t, ok) for t, ok in self._isolation_samples if t >= fault_time
            ]
            cleared = self._first_sustained(after_fault)
            if cleared is None:
                row["time_to_isolate_local_s"] = ""
                row["isolate_local_censored"] = 1
            else:
                row["time_to_isolate_local_s"] = round(cleared - fault_time, 2)
                row["isolate_local_censored"] = 0

        # Reported for both architectures, and read next to the isolation numbers:
        # a low isolation time beside a raised flag is a cost, not a success.
        row["mesh_partitioned"] = int(self._partitioned)

        # --- blast radius of a false accusation (exploratory, metrics note 2.2) ---
        live = max(len([n for n in self.simulation.network.node_ids()
                        if self.simulation.network.node(n).is_up]), 1)
        blast = 0.0
        for entry, action in applied_actions:
            if action.kind is not ActionKind.BLACKLIST_NEIGHBOR:
                continue
            for node_id in action.targets(self.simulation.network):
                if self.scenario.is_attacker(node_id):
                    continue
                # A central blacklist removes the node for the whole mesh (1.0); a
                # local one removes it from one routing table (1/live).
                blast += 1.0 if action.owner is None else 1.0 / live
        row["false_accusation_blast"] = round(blast, 4)

        # --- cost (RQ4) -----------------------------------------------------
        row["llm_calls"] = sum(entry.decision.llm_calls for entry in self.log)
        row["prompt_tokens"] = sum(entry.decision.prompt_tokens for entry in self.log)
        row["completion_tokens"] = sum(
            entry.decision.completion_tokens for entry in self.log
        )
        row["decision_latency_s"] = round(
            sum(entry.decision.latency_s for entry in self.log), 4
        )
        # How often a rejected plan had to go back to the planner (amendment A4), and
        # how often an answer was unreadable rather than merely wrong (threat L3).
        row["planner_retries"] = sum(entry.decision.retries for entry in self.log)
        row["malformed_answers"] = sum(
            entry.decision.malformed_answers for entry in self.log
        )
        row["validator_enforced"] = int(self.validator.enforce)
        return row

    # --- the cheap anomaly check ----------------------------------------------

    def _window(self, time_s: float) -> tuple[float, float]:
        """The two most recent metric buckets."""
        return (max(0.0, time_s - 2 * DEFAULT_BUCKET_S), time_s)

    def _packets_in_window(self, time_s: float) -> int:
        start, end = self._window(time_s)
        return sum(
            1 for p in self.simulation.metrics.packets if start <= p.sent_at < end
        )

    def _recent_pdr(self, time_s: float) -> float:
        start, end = self._window(time_s)
        return self.simulation.metrics.pdr(start_s=start, end_s=end)


def _fault_time(scenario: Scenario) -> float:
    """When the scenario injects its fault (the events all share one time)."""
    return min(event.time_s for event in scenario.events)
