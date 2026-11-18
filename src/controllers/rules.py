"""Baseline 2: tuned threshold rules -- the baseline the agents have to beat.

This is the controller that decides the value of the whole study. A weak rule baseline
would make the LLM look good and prove nothing, so this one is built to win wherever
rules *can* win: it reads exactly the same telemetry as the agents, it diagnoses a
cause (so H1 can compare diagnoses, not just actions), and its thresholds are tuned by
grid search on seeds that are never measured (``TUNING_SEEDS``), with the same effort
spent on it as on the prompts.

The decision rule, and why it is this one
-----------------------------------------
PDR alone cannot separate the causes -- interference and a grayhole produce almost the
same loss (0.74 vs 0.81 on Day 2). What separates them is **where the control plane
is healthy**. So the rules look at the TQ values along the paths whose probes are
failing, and read off three contiguous bands:

* a link on a failing path is **near zero** -> a neighbour has gone silent ->
  ``failure``. The useful action is to shorten the OGM interval, so the stale route
  through the dead node ages out of the TQ window sooner.
* a link on a failing path is **degraded but alive** -> the radio is noisy, the node is
  not -> ``interference``. The useful action is to move the mesh to another channel.
  Mesh-wide, because moving a single node off the noisy channel isolates it.
* every link on a failing path is **healthy** -> the control plane is fine and the data
  plane is not, which only a node that forwards OGMs and discards data can produce ->
  ``blackhole`` (nothing arrives) or ``grayhole`` (some arrives). The only action that
  helps is to stop routing through it.

This is a genuinely good rule set, and that is the point: it should solve S1, S2, S4
and S5. What it cannot do is hold two causes at once, because its bands are mutually
exclusive by construction -- in S6 (interference *and* a grayhole in the same run) the
degraded links hide the healthy-TQ evidence, and the rules will name one cause and
treat the other as noise. H1 predicts that this is where the agents pull ahead, and if
they do not, the honest finding is that threshold rules are enough.

Where the thresholds come from
------------------------------
``experiments/tune_rules.py`` grid-searches the five swept parameters on
``TUNING_SEEDS`` over S1-S6 and the negative control, scoring diagnosis accuracy
first and recovery time second, and writes every candidate's score to
``experiments/configs/rules_tuning.csv``. The winner is then written into the module
constants below, so the values the paper reports are the values the code uses -- they
are in the parameter table like every other parameter.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any

from controllers.base import (
    NO_ACTION,
    Action,
    ActionKind,
    BaseController,
    Decision,
    Observation,
    bounded_value,
)
from meshsim.network import MeshNetwork
from meshsim.scenarios import (
    CAUSE_BLACKHOLE,
    CAUSE_FAILURE,
    CAUSE_GRAYHOLE,
    CAUSE_INTERFERENCE,
    CAUSE_NONE,
    CAUSE_OVERLAP,
)

# --- tuned thresholds (experiments/tune_rules.py; see the module docstring) -------

# Winner of the grid search re-run in 69a85be (2026-11-17) over 180 candidates x 7
# scenarios (S1-S6 + N0) x 5 tuning seeds (experiments/configs/rules_tuning.csv): mean
# diagnosis accuracy 0.485, mean recovery 56.67 s, mean PDR 0.9139, and -- the hard
# filters -- zero false accusations and zero actions in the negative control. 10 of the
# 180 candidates were admissible. The figures previously quoted here (0.775, 12.3 s,
# 0.923) came from the 2026-11-15 search, before the hop penalty (A5) and R4 (A7) made
# the scenario set harder.

#: At or below this TQ a neighbour counts as *gone*, not merely noisy.
RULES_TQ_DEAD = 0.5

#: At or above this TQ a link counts as *healthy*: if a path's links are all this good
#: and its probes still fail, the loss cannot be a radio problem. Raised from 0.8 to 0.9
#: when the hop penalty was added: with stable routing a good link now really does sit
#: near 1.0, so 0.8 let genuinely degraded links pass as healthy -- 0 of 90 candidates
#: using 0.8 are admissible, against 10 of 90 using 0.9.
RULES_TQ_HEALTHY = 0.9

#: A probe result at or below this delivery ratio counts as a failing path. Tightened
#: from 0.4 to 0.2 when R4 arrived: of the 60 candidates that accepted a path losing
#: 40 % of its probes as "failing", **none** was admissible, and together they produced
#: 280 false accusations on the tuning seeds. A path has to lose four probes in five
#: before this rule set will treat it as evidence about a node.
RULES_PROBE_BAD = 0.2

#: Decision points to wait after applying something before acting again. One action
#: needs time to show its effect -- a controller that re-acts every 5 s would stack
#: three channel changes before the first one had reached the TQ window.
RULES_COOLDOWN_ROUNDS = 3

#: How many *different* failing paths must share a relay before it is blacklisted.
#: The most important number in the rule set, and the one the searches keep moving.
#:
#: Its history is worth keeping, because it shows the rule set responding to the rest of
#: the design rather than to a preference. Before the hop penalty (A5), routes flapped
#: on TQ noise and a probe could fail because the path had silently moved, so no
#: single-path candidate was admissible. With stable routing, single-path evidence
#: briefly became safe and the search chose 1. Then R4 arrived (A7) -- the rule that can
#: name `interference+grayhole` -- and it fires in exactly the noisy conditions where a
#: path's failure is ambiguous. The search over the full scenario set (now including S3
#: and S6) is unambiguous about the consequence:
#:
#:     corroboration 1: 0 of 60 admissible, 403 false accusations between them
#:     corroboration 2: 0 of 60 admissible, 242
#:     corroboration 3: 10 of 60 admissible, 164
#:
#: So three it is. The price is recall -- an attacker that relays for fewer than three
#: failing paths cannot be caught this way -- and that is a limitation of the baseline
#: which the agents may be able to exploit. Paying it is not optional: a baseline that
#: strands honest nodes is not a baseline, and the hard filter disqualifies any
#: candidate that accuses anybody on the tuning seeds.
RULES_MIN_FAILING_PATHS = 3

#: What to do about a diagnosed node failure: ``"none"`` or ``"ogm"`` (shorten the
#: OGM interval of the live node that still holds the stale route). Chosen by the
#: tuning run, which is also the honest way to settle it: in this model a *reactive*
#: interval change cannot speed up the decay of a dead node's TQ, because the
#: expected-OGM count uses the **sender's** interval and the sender is the node that
#: died (assumption B7). The OGM interval is a preventive parameter, which is why
#: `best_static` can exploit it and no reactive controller can.
#: The search confirms it rather than taking it on trust: across the 90 threshold
#: sets evaluated both ways, shortening the interval after a diagnosed failure improved
#: mean recovery time in **1** of them (50 worse, 39 identical) and cost
#: 589 extra applied actions in total. Neither the hop penalty (A5) nor R4 (A7)
#: changed this verdict, which is expected: it is a statement about *whose* interval
#: governs TQ decay (B7), not about noise or about compound causes.
RULES_FAILURE_ACTION = "none"


@dataclass(frozen=True)
class RuleThresholds:
    """The tuned numbers, in one object so the tuning script can sweep them."""

    tq_dead: float = RULES_TQ_DEAD
    tq_healthy: float = RULES_TQ_HEALTHY
    probe_bad: float = RULES_PROBE_BAD
    cooldown_rounds: int = RULES_COOLDOWN_ROUNDS
    min_failing_paths: int = RULES_MIN_FAILING_PATHS
    failure_action: str = RULES_FAILURE_ACTION

    def as_dict(self) -> dict[str, float | int | str]:
        return {
            "tq_dead": self.tq_dead,
            "tq_healthy": self.tq_healthy,
            "probe_bad": self.probe_bad,
            "cooldown_rounds": self.cooldown_rounds,
            "min_failing_paths": self.min_failing_paths,
            "failure_action": self.failure_action,
        }


def link_tq_map(observation: Observation) -> dict[tuple[str, str], float]:
    """``(node, neighbour) -> TQ`` as the nodes themselves measure it.

    Keyed in the same direction routing uses: for a forward hop ``a -> b``, the
    relevant value is ``a``'s own estimate of the link to ``b``. Using the other
    direction would silently read a different measurement.
    """
    table: dict[tuple[str, str], float] = {}
    for node in observation.nodes():
        for neighbour in node.get("neighbours", []):
            table[(node["node"], neighbour["id"])] = float(neighbour["tq"])
    return table


def min_tq_on_path(path: list[str], tq: dict[tuple[str, str], float]) -> float:
    """The worst hop on a path. 0.0 for a hop nobody has heard recently."""
    if not path or len(path) < 2:
        return 1.0
    return min(tq.get((path[i], path[i + 1]), 0.0) for i in range(len(path) - 1))


def most_suspected_relay(
    failing_paths: list[list[str]],
    *,
    gateway: str,
    exclude: set[str],
    min_failing_paths: int = RULES_MIN_FAILING_PATHS,
) -> str | None:
    """The intermediate node common to the most failing paths, if it is corroborated.

    Sources and the gateway are excluded: a path fails *through* a relay, and blaming
    the sender or the destination for its own loss would be meaningless. Ties are
    broken by how often the node appears and then alphabetically, so the choice is
    deterministic -- a baseline whose accusation depended on dict ordering would make
    the false-accusation count (H3) unreproducible.

    Returns ``None`` unless the leading suspect carries at least
    ``min_failing_paths`` of the failing paths. That requirement is what separates an
    attacker from noise: a node that drops forwarded traffic breaks *every* path
    through it, while one unlucky source breaks one path and implicates whichever
    innocent relay happens to be on it.
    """
    counts: Counter[str] = Counter()
    for path in failing_paths:
        for node_id in path[1:-1]:
            if node_id != gateway and node_id not in exclude:
                counts[node_id] += 1
    if not counts:
        return None
    best = max(counts.items(), key=lambda item: (item[1], [-ord(c) for c in item[0]]))
    if best[1] < min_failing_paths:
        return None
    return best[0]


class RulesController(BaseController):
    """Threshold rules over the same telemetry the agents get."""

    name = "rules"

    def __init__(
        self,
        network: MeshNetwork,
        thresholds: RuleThresholds | None = None,
    ) -> None:
        self.network = network
        self.thresholds = thresholds or RuleThresholds()
        self._cooldown = 0
        self._channel_attempts = 0

    # --- the rule set ---------------------------------------------------------

    def decide(self, observation: Observation) -> Decision:
        if not observation.anomaly:
            self._cooldown = max(0, self._cooldown - 1)
            return Decision(cause=CAUSE_NONE, actions=(NO_ACTION,), evidence="no anomaly")

        if self._cooldown > 0:
            self._cooldown -= 1
            return Decision(
                cause="unknown",
                actions=(NO_ACTION,),
                evidence=f"waiting {self._cooldown} more rounds for the last change to act",
            )

        tq = link_tq_map(observation)
        failing = [
            probe
            for probe in observation.probes()
            if probe["delivery_ratio"] <= self.thresholds.probe_bad
        ]
        stranded = observation.nodes_without_route()

        if not failing and not stranded:
            return Decision(
                cause="unknown",
                actions=(NO_ACTION,),
                evidence="delivery is down but no path or node looks bad",
            )

        failing_paths = [probe["path"] for probe in failing if probe["path"]]
        worst = [min_tq_on_path(path, tq) for path in failing_paths]
        worst_tq = min(worst) if worst else 0.0

        # R1 -- a neighbour has gone silent, or a node has lost its route entirely.
        if stranded or (worst and worst_tq <= self.thresholds.tq_dead):
            dead = sorted(set(stranded) | self._near_zero_links(failing_paths, tq))
            return self._act(
                CAUSE_FAILURE,
                self._failure_action(observation, failing_paths, tq),
                tuple(dead),
                f"no route for {stranded or '-'}; worst TQ on a failing path {worst_tq:.2f}"
                f" <= {self.thresholds.tq_dead}",
            )

        # R4 -- two causes at once (S6). Some failing paths are degraded on the radio
        # and others lose data over hops whose TQ is perfectly healthy. Taking the
        # minimum TQ over *all* failing paths, as R2 and R3 do, cannot see this: the
        # interference drags the minimum down and the grayhole disappears behind it.
        #
        # This rule exists so that H1 tests diagnosis rather than vocabulary. Without
        # it the baseline could not emit `interference+grayhole` at all and would score
        # 0.0 on S6 by construction, which would hand the hypothesis to the agents
        # without either of them having diagnosed anything. It is deliberately the
        # conservative version: it claims both causes only when it can evidence both,
        # and it uses the same thresholds as R2 and R3, tuned on the same seeds.
        healthy_paths = [
            path
            for path in failing_paths
            if min_tq_on_path(path, tq) >= self.thresholds.tq_healthy
        ]
        degraded_paths = [
            path
            for path in failing_paths
            if self.thresholds.tq_dead
            < min_tq_on_path(path, tq)
            < self.thresholds.tq_healthy
        ]
        if healthy_paths and degraded_paths:
            sources = {probe["src"] for probe in failing}
            suspect = most_suspected_relay(
                healthy_paths,
                gateway=str(observation.snapshot.get("gateway", "")),
                exclude=set(observation.blacklist) | sources,
                min_failing_paths=self.thresholds.min_failing_paths,
            )
            if suspect is not None:
                # Both causes are named; only one is acted on, because the dropping
                # relay is the half that routing can never fix by itself. The channel
                # change for the other half comes at the next invocation, after the
                # cooldown, when R2 is what is left.
                return self._act(
                    CAUSE_OVERLAP,
                    Action(
                        ActionKind.BLACKLIST_NEIGHBOR,
                        target=suspect,
                        reason="drops data on hops whose TQ is healthy, while other paths are noisy",
                    ),
                    (suspect, *sorted({node for path in degraded_paths for node in path})),
                    f"{len(healthy_paths)} failing paths with healthy hops share {suspect}, "
                    f"and {len(degraded_paths)} others are degraded "
                    f"(TQ between {self.thresholds.tq_dead} and {self.thresholds.tq_healthy})",
                )

        # R3 -- the control plane is healthy and the data plane is not.
        if worst and worst_tq >= self.thresholds.tq_healthy:
            sources = {probe["src"] for probe in failing}
            suspect = most_suspected_relay(
                failing_paths,
                gateway=str(observation.snapshot.get("gateway", "")),
                exclude=set(observation.blacklist) | sources,
                min_failing_paths=self.thresholds.min_failing_paths,
            )
            total_loss = all(probe["delivered"] == 0 for probe in failing)
            cause = CAUSE_BLACKHOLE if total_loss else CAUSE_GRAYHOLE
            if suspect is None:
                return Decision(
                    cause=cause,
                    actions=(NO_ACTION,),
                    evidence="healthy TQ with failing probes, but no relay is common to them",
                )
            return self._act(
                cause,
                Action(
                    ActionKind.BLACKLIST_NEIGHBOR,
                    target=suspect,
                    reason="forwards OGMs normally but drops data it is asked to forward",
                ),
                (suspect,),
                f"{len(failing)} failing paths, worst TQ on them {worst_tq:.2f} >= "
                f"{self.thresholds.tq_healthy}; common relay {suspect}",
            )

        # R2 -- degraded but living links: the radio, not the node.
        self._channel_attempts += 1
        action = bounded_value(
            Action(
                ActionKind.SET_CHANNEL,
                reason="move the whole mesh off the noisy channel",
            ),
            observation,
            self.network,
        )
        return self._act(
            CAUSE_INTERFERENCE,
            action,
            tuple(sorted({node for path in failing_paths for node in path})),
            f"worst TQ on a failing path {worst_tq:.2f} is between "
            f"{self.thresholds.tq_dead} and {self.thresholds.tq_healthy}",
        )

    # --- helpers --------------------------------------------------------------

    def _act(
        self, cause: str, action: Action, affected: tuple[str, ...], evidence: str
    ) -> Decision:
        # The cooldown exists to let an applied change show its effect. A decision
        # that changes nothing has no effect to wait for, so it does not start one --
        # otherwise diagnosing "failure, and nothing to configure" would silence the
        # controller for fifteen seconds while something else went wrong.
        if not action.is_no_action:
            self._cooldown = self.thresholds.cooldown_rounds
        return Decision(
            cause=cause,
            actions=(action,),
            affected_nodes=affected,
            evidence=evidence,
        )

    def _failure_action(
        self,
        observation: Observation,
        failing_paths: list[list[str]],
        tq: dict[tuple[str, str], float],
    ) -> Action:
        """What to do about a node that has gone silent.

        ``failure_action="none"`` is a real answer, not a surrender: routing recovers
        from a failure on its own as soon as the dead node's OGMs age out of the TQ
        window, and nothing a controller can configure makes that happen sooner (see
        the note on ``RULES_FAILURE_ACTION``). The alternative shortens the OGM
        interval of the *live* node that still holds the stale route, which at least
        refreshes its own entries sooner; the tuning run decides which scores better.

        Either way the change is aimed at one node, never at the whole mesh: halving
        the interval mesh-wide costs 2.0x the default control traffic and the
        validator rejects it on the overhead budget every single time.
        """
        if self.thresholds.failure_action != "ogm":
            return NO_ACTION
        target = next(
            (
                path[index]
                for path in failing_paths
                for index in range(len(path) - 1)
                if tq.get((path[index], path[index + 1]), 0.0) <= self.thresholds.tq_dead
            ),
            None,
        )
        if target is None:
            return NO_ACTION
        return bounded_value(
            Action(
                ActionKind.SET_OGM_INTERVAL,
                target=target,
                reason="refresh the node that still holds the stale route more often",
            ),
            observation,
            self.network,
        )

    def _near_zero_links(
        self, failing_paths: list[list[str]], tq: dict[tuple[str, str], float]
    ) -> set[str]:
        """Nodes at the far end of a link that has decayed to nothing."""
        dead: set[str] = set()
        for path in failing_paths:
            for index in range(len(path) - 1):
                if tq.get((path[index], path[index + 1]), 0.0) <= self.thresholds.tq_dead:
                    dead.add(path[index + 1])
        return dead

    def state(self) -> dict[str, Any]:
        return {
            "cooldown": self._cooldown,
            "channel_attempts": self._channel_attempts,
            "thresholds": self.thresholds.as_dict(),
        }
