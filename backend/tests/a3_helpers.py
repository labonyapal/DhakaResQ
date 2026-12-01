"""Small controlled graphs for Assignment 3 unit tests.

These tiny graphs are ONLY used to test game/search mechanics; the application itself runs on
the full Dhaka OSM graph (and benchmark subsets of it).
"""

from __future__ import annotations

from app.disruption.scenarios import SCENARIOS
from app.graph.game_graph import GameGraph
from app.graph.objective import Weights
from app.graph.road_state import BaseConditions
from app.search.game import AdversarialGame, GameConfig


def grid_graph(n: int = 4, step_deg: float = 0.002) -> GameGraph:
    """n x n two-way grid of 'secondary' roads (~220 m blocks) south-west of central Dhaka."""
    lat, lon = [], []
    for i in range(n):
        for j in range(n):
            lat.append(23.75 + i * step_deg)
            lon.append(90.38 + j * step_deg)
    eu, ev = [], []
    for i in range(n):
        for j in range(n):
            k = i * n + j
            if j + 1 < n:
                eu.append(k)
                ev.append(k + 1)
            if i + 1 < n:
                eu.append(k)
                ev.append(k + n)
    m = len(eu)
    gg = GameGraph(name=f"grid-{n}", kind="synthetic", lat=lat, lon=lon, eu=eu, ev=ev,
                   elen=[220.0] * m, espeed=[24.0] * m, ecls=["secondary"] * m,
                   ename=[f"road {e}" for e in range(m)], oneway=[0] * m)
    gg.source, gg.target = 0, n * n - 1
    return gg


def uniform_base(gg: GameGraph, c=30, w=10, d=10, s=80) -> BaseConditions:
    m = gg.n_edges
    return BaseConditions("test", 0, [c] * m, [w] * m, [d] * m, [s] * m)


def grid_game(scenario: str = "combined", n: int = 4, **cfg) -> AdversarialGame:
    gg = grid_graph(n)
    params = {"leg_m": 300.0, "max_branch": 3, "disruption_budget": 4, **cfg}
    return AdversarialGame(gg, uniform_base(gg), Weights(), SCENARIOS[scenario], GameConfig(**params))
