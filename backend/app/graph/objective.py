"""The Emergency Coordinator's objective function (identical for Minimax, Alpha-Beta and MCTS).

For a route P made of road segments e with length km(e):

    RouteCost(P) = Σ_e [ w_d · km
                       + w_c · km · congestion/100
                       + w_w · km · waterlogging/100
                       + w_r · km · damage/100
                       + w_s · km · (100 − safety)/100       (safety risk)
                       + w_t · minutes(e)
                       + severe-safety penalty ]

    minutes(e) = km / free_flow_speed(class) · 60
                 · (1 + 1.0·c/100) · (1 + 1.5·w/100) · (1 + 0.5·d/100)

    CoordinatorUtility(P) = −RouteCost(P)

Normalisation: every attribute is first mapped to [0, 1] and multiplied by the segment length,
so each term is in "km-equivalents"; travel time enters at w_t cost units per minute.

Hard constraints:
* a blocked segment has infinite cost (it is never traversable);
* with ``safety_policy="exclude"`` a segment whose safety is below the severe threshold is
  treated like a blocked one; with ``"penalty"`` (default) it receives an extra
  ``severe_safety_penalty · w_s · km``.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from app.graph.game_graph import MAX_SPEED_KMH
from app.graph.road_state import Cond

INF = math.inf
DELAY_CONGESTION = 1.0
DELAY_WATER = 1.5
DELAY_DAMAGE = 0.5


@dataclass(frozen=True)
class Weights:
    distance: float = 1.0
    congestion: float = 1.0
    waterlogging: float = 1.5
    damage: float = 1.0
    safety: float = 1.0
    time: float = 0.5
    severe_safety_threshold: int = 25
    severe_safety_penalty: float = 4.0
    safety_policy: str = "penalty"  # "penalty" | "exclude"

    def as_dict(self) -> dict:
        return asdict(self)

    def lb_per_m(self) -> float:
        """Admissible lower bound of cost per metre (all attribute terms ≥ 0, speed ≤ max)."""
        # 0.99: margin for the local metric projection used by the A* heuristics
        return 0.99 * (self.distance + self.time * 60.0 / MAX_SPEED_KMH) / 1000.0


def minutes(length_m: float, speed_kmh: float, cond: Cond) -> float:
    km = length_m / 1000.0
    return (km / speed_kmh * 60.0 * (1 + DELAY_CONGESTION * cond.c / 100)
            * (1 + DELAY_WATER * cond.w / 100) * (1 + DELAY_DAMAGE * cond.d / 100))


def edge_cost(length_m: float, speed_kmh: float, cond: Cond, W: Weights) -> float:
    if cond.blocked:
        return INF
    severe = cond.s < W.severe_safety_threshold
    if severe and W.safety_policy == "exclude":
        return INF
    km = length_m / 1000.0
    cost = (W.distance * km + W.congestion * km * cond.c / 100 + W.waterlogging * km * cond.w / 100
            + W.damage * km * cond.d / 100 + W.safety * km * (100 - cond.s) / 100
            + W.time * minutes(length_m, speed_kmh, cond))
    if severe:
        cost += W.severe_safety_penalty * W.safety * km
    return cost


def edge_breakdown(length_m: float, speed_kmh: float, cond: Cond, W: Weights) -> dict:
    """Per-term contribution (for the road inspector and reports)."""
    km = length_m / 1000.0
    mins = minutes(length_m, speed_kmh, cond)
    severe = cond.s < W.severe_safety_threshold
    return {
        "km": round(km, 4), "minutes": round(mins, 3),
        "distance": round(W.distance * km, 4),
        "congestion": round(W.congestion * km * cond.c / 100, 4),
        "waterlogging": round(W.waterlogging * km * cond.w / 100, 4),
        "damage": round(W.damage * km * cond.d / 100, 4),
        "safety_risk": round(W.safety * km * (100 - cond.s) / 100
                             + (W.severe_safety_penalty * W.safety * km if severe else 0.0), 4),
        "time": round(W.time * mins, 4),
        "severe_safety": severe,
        "total": None if cond.blocked or (severe and W.safety_policy == "exclude")
        else round(edge_cost(length_m, speed_kmh, cond, W), 4),
    }
