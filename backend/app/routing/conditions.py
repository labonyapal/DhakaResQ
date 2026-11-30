"""Scenario road conditions → per-edge traversal costs.

OSM supplies geometry only. Closures, waterlogging and congestion come from *scenario data*
(simulated), never from OSM. A closed edge gets an infinite cost (excluded from routing);
waterlogging/congestion multiply the edge's free-flow travel time.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

from app.routing.graph import RoadGraph

INF = math.inf


@dataclass
class RoadConditions:
    closed_edges: set[int] = field(default_factory=set)
    edge_factor: dict[int, float] = field(default_factory=dict)  # multiplicative slow-downs
    global_factor: float = 1.0  # citywide congestion multiplier

    def key(self) -> str:
        h = hashlib.sha1()
        h.update(repr(sorted(self.closed_edges)).encode())
        h.update(repr(sorted(self.edge_factor.items())).encode())
        h.update(repr(round(self.global_factor, 4)).encode())
        return h.hexdigest()

    def edge_costs(self, g: RoadGraph) -> list[float]:
        """Minutes to traverse each edge (INF when closed)."""
        gf = self.global_factor
        costs = [m * gf for m in g.base_minutes]
        for e, f in self.edge_factor.items():
            costs[e] *= f
        for e in self.closed_edges:
            costs[e] = INF
        return costs


NO_CONDITIONS = RoadConditions()
