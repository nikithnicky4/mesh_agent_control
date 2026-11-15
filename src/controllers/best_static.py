"""Baseline 3: the best fixed configuration for each scenario, chosen in hindsight.

An upper bound, not a competitor. It is told which scenario it is in -- which no real
controller ever knows -- and applies the configuration that a grid search already
found to be the best *static* answer to that scenario, then never touches anything
again. It is explicitly **not** part of any hypothesis test (preregistration §2); it
is reported as the ceiling that adaptation would have to reach.

Reading the result
------------------
Two outcomes are informative, and they say opposite things:

* ``agents`` close to ``best_static`` -> adaptation recovers most of what perfect
  foresight would have bought.
* ``best_static`` far above everything -> the scenario was winnable by configuration
  alone, so the control loop is solving a problem that a better default would have
  solved. That would be a finding against the paper's premise, and it has to be
  reportable.

For S4 and S5 there is a third outcome, and it is the interesting one: **no static
configuration can fix a blackhole.** No OGM interval, transmit power or channel stops
a node from discarding data it is asked to forward. So on the attack scenarios this
baseline is expected to sit at the level of ``fixed``, and the gap to a controller that
can blacklist is the part of the result that configuration cannot explain away.

The configuration comes from ``experiments/tune_best_static.py``, which searches the
grid on ``TUNING_SEEDS`` -- never on the measured seeds -- and writes
``experiments/configs/best_static.json``. If that file is missing the controller falls
back to the defaults (so it behaves exactly like ``fixed``) and says so in the run log
rather than failing silently.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from controllers.base import (
    NO_ACTION,
    Action,
    ActionKind,
    BaseController,
    Decision,
    Observation,
)
from meshsim.network import (
    DEFAULT_CHANNEL,
    DEFAULT_OGM_INTERVAL_S,
    DEFAULT_TX_POWER_DBM,
    MeshNetwork,
)

CONFIG_PATH = (
    Path(__file__).resolve().parent.parent.parent
    / "experiments"
    / "configs"
    / "best_static.json"
)

#: What the grid search may choose from. Transmit power includes 15 dBm although it
#: is expected to lose: at 80 m spacing it drops the range below the spacing and
#: breaks the grid, and showing that in the search output is better than quietly
#: leaving the action out (see the note in controllers/base.py).
SEARCH_GRID: dict[str, tuple[float | int, ...]] = {
    "ogm_interval_s": (0.5, 1.0, 2.0, 5.0),
    "tx_power_dbm": (15.0, 20.0),
    "channel": (1, 6),
}

DEFAULT_CONFIG: dict[str, float | int] = {
    "ogm_interval_s": DEFAULT_OGM_INTERVAL_S,
    "tx_power_dbm": DEFAULT_TX_POWER_DBM,
    "channel": DEFAULT_CHANNEL,
}


def load_best_configs(path: Path | str = CONFIG_PATH) -> dict[str, dict[str, Any]]:
    """The per-scenario winners, or an empty dict if the search has not been run."""
    config_path = Path(path)
    if not config_path.exists():
        return {}
    data = json.loads(config_path.read_text(encoding="utf-8"))
    return dict(data.get("best", {}))


class BestStaticController(BaseController):
    """Applies one hindsight-optimal configuration at t = 0 and then stops."""

    name = "best_static"

    def __init__(
        self,
        scenario_id: str,
        *,
        config_path: Path | str = CONFIG_PATH,
        config: dict[str, float | int] | None = None,
    ) -> None:
        self.scenario_id = scenario_id
        if config is not None:
            self.config = dict(config)
            self.source = "explicit"
        else:
            configs = load_best_configs(config_path)
            entry = configs.get(scenario_id)
            self.config = dict(entry or DEFAULT_CONFIG)
            self.source = "tuned" if entry else "defaults (grid search not run)"

    def startup(self, network: MeshNetwork) -> Decision | None:
        """One plan, before any traffic: set the configuration and never revisit it.

        Only the settings that actually differ from the current ones become actions,
        so the usual case -- a winner that keeps one or two defaults -- produces a
        smaller plan and a cleaner log.
        """
        actions: list[Action] = []
        sample = network.node(network.node_ids()[0])
        if float(self.config["ogm_interval_s"]) != sample.ogm_interval_s:
            actions.append(
                Action(
                    ActionKind.SET_OGM_INTERVAL,
                    value=float(self.config["ogm_interval_s"]),
                    reason=f"hindsight-optimal static config for {self.scenario_id}",
                )
            )
        if float(self.config["tx_power_dbm"]) != sample.tx_power_dbm:
            actions.append(
                Action(
                    ActionKind.SET_TX_POWER,
                    value=float(self.config["tx_power_dbm"]),
                    reason=f"hindsight-optimal static config for {self.scenario_id}",
                )
            )
        if int(self.config["channel"]) != sample.channel:
            actions.append(
                Action(
                    ActionKind.SET_CHANNEL,
                    value=int(self.config["channel"]),
                    reason=f"hindsight-optimal static config for {self.scenario_id}",
                )
            )
        if not actions:
            return None
        return Decision(
            cause="none",
            actions=tuple(actions),
            evidence=f"static configuration from {self.source}: {self.config}",
            notes={"phase": "startup", "config": dict(self.config)},
        )

    def decide(self, observation: Observation) -> Decision:
        """Never reacts: that is what makes it *static*."""
        return Decision(
            cause="unknown" if observation.anomaly else "none",
            actions=(NO_ACTION,),
            evidence="best_static does not react at runtime",
        )
