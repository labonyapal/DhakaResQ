"""Disruption Agent (MIN) action types and their effect on the ACTUAL / REPORTED road layers.

Physical disruptions change the ACTUAL road and are reported truthfully (both layers updated).
Misinformation changes ONLY the REPORTED layer; the ACTUAL condition is never overwritten.
False congestion / waterlogging reports can UNDERSTATE a problem on an alternative road (luring
the coordinator onto it, e.g. actual 80 → reported 20) or OVERSTATE it on the coordinator's
planned road (scaring it off a good road, e.g. actual 20 → reported 80). False safety reports
always present an unsafe road (actual ≤ 50) as safe (90).
"""

from __future__ import annotations

from dataclasses import dataclass

from app.graph.road_state import Cond, clip

NOOP = "no_disruption"
CONGESTION_UP = "increase_congestion"
WATER_UP = "increase_waterlogging"
WATER_DOWN = "decrease_waterlogging"
BLOCK = "block_road"
FALSE_CONGESTION = "false_congestion"
FALSE_WATER = "false_waterlogging"
FALSE_SAFETY = "false_safety"

PHYSICAL = (BLOCK, WATER_UP, CONGESTION_UP, WATER_DOWN)
MISINFORMATION = (FALSE_SAFETY, FALSE_CONGESTION, FALSE_WATER)
# Deterministic order used by every algorithm (most damaging kinds first helps α-β, but the
# order is identical for Minimax, Alpha-Beta and MCTS so comparisons stay fair).
ORDER = (BLOCK, WATER_UP, CONGESTION_UP, FALSE_SAFETY, FALSE_CONGESTION, FALSE_WATER,
         WATER_DOWN, NOOP)

ACTION_INFO = {
    CONGESTION_UP: {"letter": "A", "label": "Increase congestion", "layer": "actual+reported"},
    WATER_UP: {"letter": "B", "label": "Increase waterlogging", "layer": "actual+reported"},
    WATER_DOWN: {"letter": "C", "label": "Decrease waterlogging", "layer": "actual+reported"},
    BLOCK: {"letter": "D", "label": "Block a road", "layer": "actual+reported"},
    FALSE_CONGESTION: {"letter": "E", "label": "False congestion information", "layer": "reported"},
    FALSE_WATER: {"letter": "F", "label": "False waterlogging information", "layer": "reported"},
    FALSE_SAFETY: {"letter": "G", "label": "False road-safety information", "layer": "reported"},
    NOOP: {"letter": "H", "label": "No disruption", "layer": "none"},
}


@dataclass(frozen=True)
class DisruptionParams:
    congestion_step: int = 20  # +20 points on the 0–100 scale
    water_up_step: int = 50  # +50 points
    water_down_step: int = 40  # −40 points
    false_congestion_drop: int = 60  # e.g. actual 80 → reported 20
    false_water_drop: int = 40  # e.g. actual 70 → reported 30
    false_safety_value: int = 90  # unsafe road reported as safe (90)
    false_congestion_raise: int = 60  # over-report: e.g. actual 20 → reported 80
    false_water_raise: int = 50  # over-report: e.g. actual 10 → reported 60
    min_congestion_to_lie: int = 40
    min_water_to_lie: int = 30
    max_safety_to_lie: int = 50

    def as_dict(self) -> dict:
        return self.__dict__.copy()


UNDER, OVER = "under", "over"  # misinformation direction (understate / overstate a problem)


def is_applicable(kind: str, act: Cond, rep: Cond, p: DisruptionParams, variant: str = UNDER) -> bool:
    """Whether the action would change anything on this segment (only legal actions are offered)."""
    if kind == NOOP:
        return True
    if act.blocked:
        return False  # a closed road cannot be disrupted further
    if kind == CONGESTION_UP:
        return act.c < 100
    if kind == WATER_UP:
        return act.w < 100
    if kind == WATER_DOWN:
        return act.w >= 10
    if kind == BLOCK:
        return True
    if kind == FALSE_CONGESTION:
        if variant == OVER:
            return rep.c < clip(act.c + p.false_congestion_raise)
        return act.c >= p.min_congestion_to_lie and rep.c > max(0, act.c - p.false_congestion_drop)
    if kind == FALSE_WATER:
        if variant == OVER:
            return rep.w < clip(act.w + p.false_water_raise)
        return act.w >= p.min_water_to_lie and rep.w > max(0, act.w - p.false_water_drop)
    if kind == FALSE_SAFETY:
        return act.s <= p.max_safety_to_lie and rep.s < p.false_safety_value
    raise ValueError(kind)


def apply_disruption(kind: str, act: Cond, rep: Cond, p: DisruptionParams,
                     variant: str = UNDER) -> tuple[Cond, Cond]:
    """New (actual, reported) condition of the targeted segment."""
    if kind == CONGESTION_UP:
        c = clip(act.c + p.congestion_step)
        return act._replace(c=c), rep._replace(c=c)
    if kind == WATER_UP:
        w = clip(act.w + p.water_up_step)
        return act._replace(w=w), rep._replace(w=w)
    if kind == WATER_DOWN:
        w = clip(act.w - p.water_down_step)
        return act._replace(w=w), rep._replace(w=w)
    if kind == BLOCK:
        return act._replace(blocked=True), rep._replace(blocked=True)
    if kind == FALSE_CONGESTION:  # ACTUAL unchanged
        if variant == OVER:
            return act, rep._replace(c=clip(act.c + p.false_congestion_raise))
        return act, rep._replace(c=clip(act.c - p.false_congestion_drop))
    if kind == FALSE_WATER:
        if variant == OVER:
            return act, rep._replace(w=clip(act.w + p.false_water_raise))
        return act, rep._replace(w=clip(act.w - p.false_water_drop))
    if kind == FALSE_SAFETY:
        return act, rep._replace(s=max(act.s, p.false_safety_value))
    if kind == NOOP:
        return act, rep
    raise ValueError(kind)
