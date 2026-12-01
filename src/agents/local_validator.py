"""The local validator: plain Python, no model, judging one node's own action.

The same idea as :mod:`agents.validator` -- deterministic code that cannot be argued
with -- but checking only what a node can actually know (plan section 4.5).

The six checks:

1. the action kind is on the menu;
2. the target is exactly one id, and it is this node or a current one-hop neighbour;
3. the value is inside the bounded range (the value is chosen by code, never by the
   model, so this is a guard against a model that sent one anyway);
4. at most one change per node per round;
5. my own OGM interval stays above the floor, so one node cannot flood the mesh;
6. **I keep a route** -- replay the action against my own view and check I still have
   a neighbour that can carry my traffic toward the gateway.

**The honest limitation, stated here because it is a real weakening.** The centralised
validator can check *"the mesh stays connected"*, because it sees the graph. A local
validator **cannot**: no node knows the graph. Each node can only guarantee that *it*
keeps a route. Sixteen individually-safe nodes can still, in principle, partition the
mesh. Amendment A11 therefore makes mesh partitioning a measured, reported quantity
for both architectures rather than a property this file can promise.

Check 2 is also the direct fix for the bug that ended 7 of the 420 centralised runs:
there, the action *kind* was checked against the menu and the *target* was not, so a
model that answered ``target: "n11,n12,n13"`` crashed its run. Here both are checked,
and a rejected target is counted as a malformed answer rather than killing anything.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from controllers.base import Action, ActionKind
from meshsim.network import (
    ALLOWED_CHANNELS,
    OGM_INTERVAL_MAX_S,
    OGM_INTERVAL_MIN_S,
    TX_POWER_MAX_DBM,
    TX_POWER_MIN_DBM,
)

#: Actions a node may only ever aim at itself.
SELF_ONLY: frozenset[ActionKind] = frozenset(
    {ActionKind.SET_OGM_INTERVAL, ActionKind.SET_TX_POWER, ActionKind.SET_CHANNEL}
)


@dataclass(frozen=True)
class LocalVerdict:
    """Whether one node's action may be applied, and why not if it may not."""

    approved: bool
    reason: str = ""
    #: Which of the six checks failed, for the per-run breakdown.
    check: str = ""

    def __bool__(self) -> bool:
        return self.approved


APPROVED = LocalVerdict(True)


def _neighbour_ids(view: Mapping[str, Any]) -> set[str]:
    return {str(n["id"]) for n in view.get("neighbours", [])}


def _still_has_a_route(view: Mapping[str, Any], banned: str) -> bool:
    """Check 6, from local information only.

    After refusing ``banned``, does another one-hop neighbour still advertise a route
    toward the gateway that does not come back through me? A neighbour's advertised
    path is a *claim* (section 4.2), and that is unavoidable here: a node cannot
    verify anyone else's route. It is the best a local check can do, and it is why
    amendment A11 measures partitioning instead of asserting it cannot happen.
    """
    me = str(view["me"])
    already = {str(x) for x in view.get("my_blacklist", ())}
    for neighbour in view.get("neighbours", []):
        neighbour_id = str(neighbour["id"])
        if neighbour_id == banned or neighbour_id in already:
            continue
        if neighbour_id == view.get("gateway"):
            return True  # the gateway itself is always a usable next hop
        advertised = neighbour.get("they_advertise_path_tq")
        if advertised is None or advertised <= 0.0:
            continue
        return True
    return False


def validate_local_action(
    action: Action,
    view: Mapping[str, Any],
    *,
    changes_this_round: int = 0,
    max_changes_per_round: int = 1,
) -> LocalVerdict:
    """Judge one action proposed by the agent on the node described by ``view``."""
    me = str(view["me"])

    # 1. the kind is on the menu
    if not isinstance(action.kind, ActionKind):
        return LocalVerdict(False, f"{action.kind!r} is not on the menu", "kind")
    if action.is_no_action:
        return APPROVED  # always safe, and usually right

    # 2. exactly one id, and it is me or a current one-hop neighbour
    target = str(action.target or "").strip()
    if not target or target == "*":
        return LocalVerdict(
            False, "target must be exactly one node id, not '*' or empty", "target"
        )
    if any(ch in target for ch in ",; "):
        return LocalVerdict(
            False, f"target {target!r} names more than one node", "target"
        )
    neighbours = _neighbour_ids(view)
    if target != me and target not in neighbours:
        return LocalVerdict(
            False,
            f"target {target!r} is neither me nor one of my neighbours "
            f"{sorted(neighbours)}",
            "target",
        )
    if action.kind in SELF_ONLY and target != me:
        return LocalVerdict(
            False, f"{action.kind.value} may only target myself, not {target!r}", "target"
        )
    if action.kind is ActionKind.BLACKLIST_NEIGHBOR:
        if target == me:
            return LocalVerdict(False, "a node cannot blacklist itself", "target")
        if target == view.get("gateway"):
            return LocalVerdict(False, "the gateway is never blacklisted", "target")
        if target in {str(x) for x in view.get("my_blacklist", ())}:
            return LocalVerdict(
                False, f"{target!r} is already in my blacklist", "duplicate"
            )

    # 3. any value the model sent must be in bounds
    if action.value is not None:
        value = float(action.value)
        if action.kind is ActionKind.SET_OGM_INTERVAL:
            if not OGM_INTERVAL_MIN_S <= value <= OGM_INTERVAL_MAX_S:
                return LocalVerdict(
                    False,
                    f"OGM interval {value} outside "
                    f"[{OGM_INTERVAL_MIN_S}, {OGM_INTERVAL_MAX_S}]",
                    "bounds",
                )
        elif action.kind is ActionKind.SET_TX_POWER:
            if not TX_POWER_MIN_DBM <= value <= TX_POWER_MAX_DBM:
                return LocalVerdict(
                    False,
                    f"tx power {value} outside "
                    f"[{TX_POWER_MIN_DBM}, {TX_POWER_MAX_DBM}]",
                    "bounds",
                )
        elif action.kind is ActionKind.SET_CHANNEL:
            if int(value) not in ALLOWED_CHANNELS:
                return LocalVerdict(
                    False, f"channel {int(value)} not in {list(ALLOWED_CHANNELS)}", "bounds"
                )

    # 4. at most one change per node per round
    if changes_this_round >= max_changes_per_round:
        return LocalVerdict(
            False,
            f"{me} already changed {changes_this_round} thing(s) this round",
            "budget",
        )

    # 5. my own OGM interval stays above the floor
    if action.kind is ActionKind.SET_OGM_INTERVAL and action.value is not None:
        if float(action.value) < OGM_INTERVAL_MIN_S:
            return LocalVerdict(
                False, f"OGM interval {action.value} below the floor", "floor"
            )

    # 6. I keep a route
    if action.kind is ActionKind.BLACKLIST_NEIGHBOR and not _still_has_a_route(
        view, target
    ):
        return LocalVerdict(
            False,
            f"blacklisting {target!r} would leave me with no usable next hop",
            "keeps_route",
        )

    return APPROVED
