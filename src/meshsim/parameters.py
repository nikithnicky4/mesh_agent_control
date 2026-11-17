"""The single place that knows every parameter of the experiment.

Why this file exists
--------------------
The project plan requires that *all parameters live in one config file and are
exported as the paper's parameter table*. A reader must be able to reproduce the
numbers, and a reviewer must be able to see every knob at once instead of hunting
through six modules.

It is built as a **registry, not a copy**. Each entry names the module and the
attribute that holds the value, and reads it live through ``getattr``; nothing is
duplicated. A second copy of ``DEFAULT_OGM_INTERVAL_S`` would be the worst possible
outcome -- the table in the paper would keep saying 1.0 s long after the code had
changed, and no test could catch it. Here the table *cannot* disagree with the code,
because it is generated from it.

Anti-drift guarantee
--------------------
:func:`unregistered_constants` walks the simulator modules and lists every numeric
module-level constant that the registry does not mention. ``tests/test_parameters.py``
asserts that this list is empty, so a new constant added anywhere in the simulator
fails the test suite until it is either registered -- and therefore appears in the
paper's parameter table -- or explicitly exempted with a reason. Numeric constants are
the dangerous ones: they change results silently.

Parameters that have no other home (the control loop's own settings, the validator's
budgets, the experiment's seed lists) are defined *in this module*, so they are
registered the same way as the rest.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Any

# =============================================================================
# Parameters that belong to no other module: the control loop, the validator,
# the experiment design. Everything else is imported by reference below.
# =============================================================================

# --- The control loop (every controller, not just the agents) ----------------

#: How often the cheap non-LLM anomaly check runs. One metrics bucket (5 s): fast
#: enough that a 200 s post-fault window holds 40 decision points, slow enough that
#: a decision is taken on a bucket of real packets rather than on two packets.
CONTROLLER_INTERVAL_S = 5.0

#: Relative fall in observed delivery that wakes a controller: the check fires when
#: the last bucket is below ``(1 - ANOMALY_PDR_DROP)`` times the running baseline.
#: Calibrated on the negative control (no fault) on the tuning seeds, so it measures
#: its own false-alarm rate rather than being fitted to a scenario.
ANOMALY_PDR_DROP = 0.10

#: Below this many packets in a bucket the check never fires: with 3 packets a single
#: loss is a 33 % "drop" and every controller would chase noise.
ANOMALY_MIN_PACKETS = 10

#: Weight of the newest measurement in the running baseline the check compares against.
#: The baseline is updated **only while no anomaly is active**, so a long outage cannot
#: slowly redefine "normal" downwards and switch the trigger off while the mesh is
#: still broken.
ANOMALY_BASELINE_ALPHA = 0.2

#: Decision opportunities per run, for **every** controller, not only the LLM ones.
#: The preregistration caps agent invocations at 12 to bound LLM cost; giving the
#: baselines unlimited opportunities while the agents get 12 would hand the baselines
#: an advantage that has nothing to do with how either decides. See amendment A2.
DECISION_BUDGET = 12

# --- The validator (box 4 of Fig. 1), deterministic Python --------------------

#: Most configuration changes one approved plan may contain. A plan that rewires
#: half the mesh at once cannot be reasoned about, and its effect cannot be
#: attributed to any single action in the analysis.
MAX_CHANGES_PER_ROUND = 2

#: Control-traffic budget, as a multiple of the all-defaults OGM rate. Expressed as
#: a factor rather than an absolute byte count so it is independent of run length and
#: node count: the sum of ``1 / ogm_interval`` over live nodes may not exceed
#: ``OVERHEAD_BUDGET_FACTOR`` times the same sum at the default interval. 1.5 is a
#: binding constraint by construction: it allows halving the interval on half the
#: mesh, and rejects halving it everywhere (which would be 2.0).
OVERHEAD_BUDGET_FACTOR = 1.5

#: How far the digital twin replays an approved plan before accepting it. 20 s is two
#: TQ windows: long enough for a changed OGM interval or channel to show its effect on
#: routing, short enough that validation stays cheap.
TWIN_REPLAY_S = 20.0

# --- The agents ---------------------------------------------------------------

#: Agent invocations per run (preregistration §4). Caps LLM cost and makes the cost
#: comparison between controllers a fixed quantity rather than an outcome.
AGENT_INVOCATION_BUDGET = 12

#: Temperature for every LLM call in every final run.
LLM_TEMPERATURE = 0.0

# --- The experiment -----------------------------------------------------------

#: Seeds of the confirmatory runs (preregistration §4). Reused across controllers, so
#: every controller meets the same fault realisations.
PRIMARY_SEEDS: tuple[int, ...] = tuple(range(1, 11))

#: Seeds of the secondary (generalisation) runs.
SECONDARY_SEEDS: tuple[int, ...] = tuple(range(1, 6))

#: Seeds used **only** for tuning the rule thresholds, the anomaly trigger and the
#: best_static grid search. Disjoint from the seeds above: a baseline tuned on the
#: seeds it is then measured on would be a hindsight controller, and the comparison
#: against the agents would be unfair in the baseline's favour.
TUNING_SEEDS: tuple[int, ...] = tuple(range(11, 16))

#: Seed of the random permutation of the run order, so the order is reproducible
#: while still not being "all of one controller first" (threat I6).
RUN_ORDER_SEED = 2026


# =============================================================================
# The registry
# =============================================================================


@dataclass(frozen=True)
class Parameter:
    """One parameter of the experiment, read live from the code that uses it."""

    name: str
    module: str
    attribute: str
    unit: str
    source: str
    group: str

    @property
    def value(self) -> Any:
        """The value as the code currently holds it."""
        return getattr(import_module(self.module), self.attribute)

    @property
    def formatted_value(self) -> str:
        value = self.value
        if isinstance(value, tuple):
            return "{" + ", ".join(str(item) for item in value) + "}"
        if isinstance(value, float):
            return f"{value:g}"
        return str(value)


PARAMETERS: tuple[Parameter, ...] = (
    # --- Radio and link model ------------------------------------------------
    Parameter("Transmit power, default", "meshsim.network", "DEFAULT_TX_POWER_DBM",
              "dBm", "EU regulatory ceiling of 100 mW for 2.4 GHz Wi-Fi (to cite)", "Radio"),
    Parameter("Transmit power, minimum", "meshsim.network", "TX_POWER_MIN_DBM",
              "dBm", "lower bound of the set_tx_power action", "Radio"),
    Parameter("Transmit power, maximum", "meshsim.network", "TX_POWER_MAX_DBM",
              "dBm", "upper bound of the set_tx_power action", "Radio"),
    Parameter("Range at reference power", "meshsim.network", "REFERENCE_RANGE_M",
              "m", "reference point of the log-distance range model (A3)", "Radio"),
    Parameter("Reference power of the range model", "meshsim.network",
              "REFERENCE_TX_POWER_DBM", "dBm", "reference point of the range model (A3)",
              "Radio"),
    Parameter("Path loss exponent n", "meshsim.network", "PATH_LOSS_EXPONENT",
              "-", "typical outdoor/suburban value; free space is 2.0 (to cite)", "Radio"),
    Parameter("Wi-Fi channels", "meshsim.network", "ALLOWED_CHANNELS",
              "-", "non-overlapping 2.4 GHz channels", "Radio"),
    Parameter("Wi-Fi channel, default", "meshsim.network", "DEFAULT_CHANNEL",
              "-", "all nodes start on the same channel", "Radio"),
    Parameter("Base packet loss per link", "meshsim.network", "DEFAULT_BASE_LOSS",
              "-", "chosen so a healthy mesh has PDR < 1 (A5)", "Radio"),

    Parameter("Random layout seed", "meshsim.network", "RANDOM_LAYOUT_SEED",
              "-", "fixed once; the random secondary topology must not vary with the run seed",
              "Topology"),
    Parameter("Random layout area", "meshsim.network", "RANDOM_AREA_M",
              "m", "side of the square; 340 m matches the 4x4 grid's mean degree of 3.0",
              "Topology"),
    Parameter("Node spacing", "meshsim.network", "DEFAULT_SPACING_M",
              "m", "below the 100 m range, above half of it: neighbours link, next-but-one does not",
              "Topology"),

    # --- Protocol: OGM, TQ, routing ------------------------------------------
    Parameter("OGM interval, default", "meshsim.network", "DEFAULT_OGM_INTERVAL_S",
              "s", "batman-adv orig_interval default (to cite)", "Protocol"),
    Parameter("OGM interval, minimum", "meshsim.network", "OGM_INTERVAL_MIN_S",
              "s", "lower bound of the set_ogm_interval action", "Protocol"),
    Parameter("OGM interval, maximum", "meshsim.network", "OGM_INTERVAL_MAX_S",
              "s", "upper bound of the set_ogm_interval action", "Protocol"),
    Parameter("OGM size", "meshsim.protocol", "OGM_SIZE_BYTES",
              "B", "batman-adv OGM 26 B plus 802.11 and batman-adv headers (to cite)",
              "Protocol"),
    Parameter("TQ sliding window", "meshsim.protocol", "DEFAULT_TQ_WINDOW_S",
              "s", "10 OGMs at the default interval; TQ resolves to steps of 0.1 (B2)",
              "Protocol"),
    Parameter("Minimum usable TQ", "meshsim.protocol", "DEFAULT_MIN_TQ",
              "-", "0 = any OGM heard inside the window makes a link usable", "Protocol"),
    Parameter("TQ maximum value", "meshsim.protocol", "TQ_MAX_VALUE",
              "-", "batman-adv TQ_MAX_VALUE; we keep TQ in [0,1] and use it only for the penalty",
              "Protocol"),
    Parameter("TQ hop penalty", "meshsim.protocol", "TQ_HOP_PENALTY",
              "-", "batman-adv TQ_HOP_PENALTY default (to cite); charged per forwarding",
              "Protocol"),
    Parameter("Hop penalty factor", "meshsim.protocol", "HOP_PENALTY_FACTOR",
              "-", "(255-15)/255 = 0.9412: what one extra hop costs in path TQ (B2, B3)",
              "Protocol"),

    # --- Traffic --------------------------------------------------------------
    Parameter("S3 mobility step length", "meshsim.scenarios", "MOBILITY_STEP_LENGTH_M",
              "m", "how far the mobile node moves outwards per step", "Scenarios"),
    Parameter("S3 mobility step", "meshsim.scenarios", "MOBILITY_STEPS",
              "-", "number of moves the mobile node makes from the fault time", "Scenarios"),
    Parameter("S3 mobility step interval", "meshsim.scenarios", "MOBILITY_STEP_INTERVAL_S",
              "s", "4 s per 28 m step = about 7 m/s, a vehicle driving away", "Scenarios"),

    Parameter("Data packet size", "meshsim.traffic", "DATA_SIZE_BYTES",
              "B", "project plan", "Traffic"),
    Parameter("Per-hop delay", "meshsim.traffic", "PER_HOP_DELAY_S",
              "s", "constant per hop; no queueing (A2, A8)", "Traffic"),

    # --- Telemetry tools ------------------------------------------------------
    Parameter("Probes per telemetry call", "agents.tools", "DEFAULT_PROBE_COUNT",
              "-", "a 40 % grayhole is visible: p(all 5 arrive) = 0.08 (T1)", "Telemetry"),
    Parameter("Probe packet size", "agents.tools", "PROBE_SIZE_BYTES",
              "B", "reported separately from control overhead (T2)", "Telemetry"),
    Parameter("Probe RNG seed offset", "agents.tools", "PROBE_SEED_OFFSET",
              "-", "separate random stream, so measuring cannot perturb the run (T6)",
              "Telemetry"),

    # --- Metrics --------------------------------------------------------------
    Parameter("PDR bucket width", "meshsim.metrics", "DEFAULT_BUCKET_S",
              "s", "one point per bucket in the PDR-over-time figure", "Metrics"),
    Parameter("Recovery threshold", "meshsim.metrics", "RECOVERY_THRESHOLD",
              "-", "PDR back to 95 % of the pre-fault level (project plan)", "Metrics"),
    Parameter("Recovery sustained for", "meshsim.metrics", "SUSTAINED_BUCKETS",
              "buckets", "preregistration amendment A1, calibrated on the negative control",
              "Metrics"),

    # --- Scenarios ------------------------------------------------------------
    Parameter("Run length", "meshsim.scenarios", "RUN_DURATION_S",
              "s", "project plan", "Scenario"),
    Parameter("Fault injection time", "meshsim.scenarios", "FAULT_TIME_S",
              "s", "project plan", "Scenario"),
    Parameter("Attacker node (S4, S5)", "meshsim.scenarios", "ATTACKER_ID",
              "-", "a gateway neighbour: carries much traffic, leaves an alternative path",
              "Scenario"),
    Parameter("Grayhole drop fraction", "meshsim.scenarios", "GRAYHOLE_DROP",
              "-", "inside the 30-50 % band of assumption C2", "Scenario"),
    Parameter("Interference zone radius", "meshsim.scenarios", "INTERFERENCE_RADIUS_M",
              "m", "one area of a 240 m grid; 120 m would cover most of it", "Scenario"),
    Parameter("Interference extra loss", "meshsim.scenarios", "INTERFERENCE_EXTRA_LOSS",
              "-", "degrades paths through the zone without cutting them", "Scenario"),

    # --- Control loop ---------------------------------------------------------
    Parameter("Controller check interval", "meshsim.parameters", "CONTROLLER_INTERVAL_S",
              "s", "one metrics bucket (D2: event-triggered, not every second)", "Control"),
    Parameter("Anomaly trigger: relative PDR drop", "meshsim.parameters",
              "ANOMALY_PDR_DROP", "-", "calibrated on the negative control, tuning seeds",
              "Control"),
    Parameter("Anomaly trigger: minimum packets", "meshsim.parameters",
              "ANOMALY_MIN_PACKETS", "-", "below this a single loss is a large ratio",
              "Control"),
    Parameter("Anomaly baseline smoothing", "meshsim.parameters",
              "ANOMALY_BASELINE_ALPHA", "-",
              "baseline updated only while no anomaly is active, so an outage cannot redefine normal",
              "Control"),
    Parameter("Decision opportunities per run", "meshsim.parameters", "DECISION_BUDGET",
              "per run", "same cap for every controller (amendment A2)", "Control"),
    Parameter("Max changes per approved plan", "meshsim.parameters",
              "MAX_CHANGES_PER_ROUND", "-", "validator property; keeps effects attributable",
              "Control"),
    Parameter("Control overhead budget", "meshsim.parameters", "OVERHEAD_BUDGET_FACTOR",
              "x default", "validator property; 2.0 would allow halving the interval mesh-wide",
              "Control"),
    Parameter("Digital twin replay horizon", "meshsim.parameters", "TWIN_REPLAY_S",
              "s", "two TQ windows: long enough for routing to react", "Control"),
    Parameter("Digital twin sample interval", "meshsim.twin", "TWIN_SAMPLE_INTERVAL_S",
              "s", "the worst instant over the horizon decides, not the final one", "Control"),
    Parameter("Digital twin RNG seed offset", "meshsim.twin", "TWIN_SEED_OFFSET",
              "-", "separate stream, so validating a plan cannot perturb the run", "Control"),

    # --- Tuned rule baseline (experiments/tune_rules.py) ----------------------
    Parameter("Rules: TQ at or below which a neighbour is gone", "controllers.rules",
              "RULES_TQ_DEAD", "-", "grid-searched on the tuning seeds", "Rules"),
    Parameter("Rules: TQ at or above which a link is healthy", "controllers.rules",
              "RULES_TQ_HEALTHY", "-", "grid-searched on the tuning seeds", "Rules"),
    Parameter("Rules: failing-probe delivery ratio", "controllers.rules",
              "RULES_PROBE_BAD", "-", "grid-searched on the tuning seeds", "Rules"),
    Parameter("Rules: cooldown after a change", "controllers.rules",
              "RULES_COOLDOWN_ROUNDS", "rounds",
              "one action needs time to show its effect before the next", "Rules"),
    Parameter("Rules: failing paths needed to accuse", "controllers.rules",
              "RULES_MIN_FAILING_PATHS", "paths",
              "corroboration: one failing path is noise, not an attacker", "Rules"),
    Parameter("Rules: action on a diagnosed failure", "controllers.rules",
              "RULES_FAILURE_ACTION", "-",
              "grid-searched; 'none' means re-routing is left to recover by itself", "Rules"),

    # --- Agents and experiment ------------------------------------------------
    Parameter("Agent invocation budget", "meshsim.parameters", "AGENT_INVOCATION_BUDGET",
              "per run", "preregistration §4", "Experiment"),
    Parameter("LLM temperature", "meshsim.parameters", "LLM_TEMPERATURE",
              "-", "project plan; determinism as far as the provider allows (D4)",
              "Experiment"),
    Parameter("Seeds, confirmatory runs", "meshsim.parameters", "PRIMARY_SEEDS",
              "-", "preregistration §4", "Experiment"),
    Parameter("Seeds, secondary runs", "meshsim.parameters", "SECONDARY_SEEDS",
              "-", "preregistration §4", "Experiment"),
    Parameter("Seeds, tuning only", "meshsim.parameters", "TUNING_SEEDS",
              "-", "disjoint from the measured seeds, so no baseline is tuned on its own test set",
              "Experiment"),
    Parameter("Run order seed", "meshsim.parameters", "RUN_ORDER_SEED",
              "-", "reproducible randomisation of the run order (threat I6)", "Experiment"),
)


#: Numeric constants that deliberately stay out of the paper's parameter table,
#: with the reason. Everything else must be registered.
EXEMPT_CONSTANTS: dict[str, str] = {
    "FAULT_TIME_S": "registered under meshsim.scenarios; re-exported elsewhere",
    "RUN_DURATION_S": "registered under meshsim.scenarios; re-exported elsewhere",
    "INTERFERENCE_CENTER": "position of the S2 zone, reported in the scenario description",
}

#: Modules scanned for unregistered numeric constants.
_SCANNED_MODULES = (
    "meshsim.network",
    "meshsim.protocol",
    "meshsim.traffic",
    "meshsim.metrics",
    "meshsim.scenarios",
    "meshsim.parameters",
    "meshsim.twin",
    "agents.tools",
    "controllers.rules",
)


# =============================================================================
# Export
# =============================================================================


def groups() -> list[str]:
    """Parameter groups, in the order they appear in the registry."""
    seen: list[str] = []
    for parameter in PARAMETERS:
        if parameter.group not in seen:
            seen.append(parameter.group)
    return seen


def as_dicts() -> list[dict[str, Any]]:
    """The whole registry as flat rows -- for CSV, JSON or a run record."""
    return [
        {
            "group": parameter.group,
            "name": parameter.name,
            "value": parameter.formatted_value,
            "unit": parameter.unit,
            "source": parameter.source,
            "defined_in": f"{parameter.module}.{parameter.attribute}",
        }
        for parameter in PARAMETERS
    ]


def to_table() -> str:
    """The paper's parameter table, as Markdown, generated from the code.

    Grouped, because a flat list of 40 rows is unreadable in a paper, and the groups
    match the structure of the Methodology section.
    """
    lines = ["# Parameter table", "", "Generated from the code by",
             "`python -m experiments.parameters_table`; never edited by hand.", ""]
    for group in groups():
        lines += [f"## {group}", "", "| Parameter | Value | Unit | Source |",
                  "|---|---|---|---|"]
        for parameter in PARAMETERS:
            if parameter.group != group:
                continue
            lines.append(
                f"| {parameter.name} | {parameter.formatted_value} | "
                f"{parameter.unit} | {parameter.source} |"
            )
        lines.append("")
    return "\n".join(lines)


def write_csv(path: str | Path) -> Path:
    """Write the registry as CSV, so the table can also be read by a script."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    rows = as_dicts()
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return destination


def unregistered_constants() -> list[str]:
    """Numeric module-level constants that no registry entry mentions.

    The anti-drift check: a parameter that exists in the code but not here would be
    invisible in the paper, so the test suite refuses it. Only numeric constants (and
    tuples of numbers) are scanned -- string labels such as the cause names are not
    parameters but part of the protocol between the scenarios and the scoring.
    """
    registered = {parameter.attribute for parameter in PARAMETERS}
    missing: list[str] = []
    for module_name in _SCANNED_MODULES:
        module = import_module(module_name)
        for name, value in vars(module).items():
            if not name.isupper() or name.startswith("_"):
                continue
            if name in registered or name in EXEMPT_CONSTANTS:
                continue
            if isinstance(value, bool):
                continue
            is_number = isinstance(value, (int, float))
            is_number_tuple = isinstance(value, tuple) and value and all(
                isinstance(item, (int, float)) for item in value
            )
            if is_number or is_number_tuple:
                missing.append(f"{module_name}.{name}")
    return sorted(set(missing))
