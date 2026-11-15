"""Baseline 1: the defaults, never changed.

This is how a mesh is actually deployed -- settings chosen once at installation and
never revisited -- and therefore the honest floor every other controller must beat.
It is not a straw man: batman-adv's defaults are good defaults, and on a mesh where
nothing goes wrong this controller is optimal, because it spends nothing.

It still *observes*. The control loop builds the same observation for it as for every
other arm and records the same trigger log, so the figures can show that the anomaly
check fired and this controller chose to do nothing about it. What it never does is
act.
"""

from __future__ import annotations

from controllers.base import NO_ACTION, BaseController, Decision, Observation
from meshsim.network import MeshNetwork


class FixedController(BaseController):
    """Does nothing, for the whole run. The comparison's zero point."""

    name = "fixed"

    def startup(self, network: MeshNetwork) -> Decision | None:
        return None

    def decide(self, observation: Observation) -> Decision:
        """Always ``no_action``, and the cause is left ``unknown``.

        It reports ``unknown`` rather than ``none`` when the anomaly check has fired:
        this controller makes no diagnosis at all, and ``none`` would mean "I looked
        and nothing is wrong", which would be scored as a diagnosis and would be wrong.
        An arm with no diagnosis step must score 0 on diagnosis accuracy by definition
        (preregistration §3), not be excused from the metric.
        """
        return Decision(
            cause="unknown" if observation.anomaly else "none",
            actions=(NO_ACTION,),
            evidence="fixed controller: configuration is never changed",
        )
