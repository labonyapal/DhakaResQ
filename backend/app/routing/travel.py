"""Travel-time table: the routing module's output consumed by the CSP builder.

For every resource base b and incident location i under a given set of road conditions:
    out[b][i]  = (minutes, km) base → incident   (forward Dijkstra from b)
    back[b][i] = minutes incident → base          (Dijkstra on the reversed graph from b)
Unreachable pairs (e.g. cut off by closures) are absent, which the CSP treats as a hard
road-accessibility violation.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from app.routing.conditions import INF, RoadConditions
from app.routing.dijkstra import sssp
from app.routing.graph import RoadGraph

log = logging.getLogger(__name__)


@dataclass
class TravelTable:
    out: dict[str, dict[int, tuple[float, float]]] = field(default_factory=dict)
    back: dict[str, dict[int, float]] = field(default_factory=dict)
    compute_ms: float = 0.0

    def forward(self, base_id: str, node: int) -> tuple[float, float] | None:
        return self.out.get(base_id, {}).get(node)

    def back_minutes(self, base_id: str, node: int) -> float | None:
        return self.back.get(base_id, {}).get(node)


def compute_travel_table(g: RoadGraph, conditions: RoadConditions,
                         base_nodes: dict[str, int], targets: set[int]) -> TravelTable:
    t0 = time.perf_counter()
    costs = conditions.edge_costs(g)
    table = TravelTable()
    if len(targets) < len(base_nodes):
        # Fewer incidents than bases: search from each incident instead (exactly equivalent).
        # reverse search from t → time base→t ; forward search from t → time t→base.
        for base_id in base_nodes:
            table.out[base_id], table.back[base_id] = {}, {}
        for t in targets:
            rdist, rkm = sssp(g, t, costs, reverse=True)
            fdist, _ = sssp(g, t, costs)
            for base_id, bnode in base_nodes.items():
                if rdist[bnode] < INF:
                    table.out[base_id][t] = (rdist[bnode], rkm[bnode])
                if fdist[bnode] < INF:
                    table.back[base_id][t] = fdist[bnode]
    else:
        for base_id, bnode in base_nodes.items():
            dist, km = sssp(g, bnode, costs)
            rdist, _ = sssp(g, bnode, costs, reverse=True)
            table.out[base_id] = {t: (dist[t], km[t]) for t in targets if dist[t] < INF}
            table.back[base_id] = {t: rdist[t] for t in targets if rdist[t] < INF}
    table.compute_ms = (time.perf_counter() - t0) * 1000
    log.info("Travel table: %d bases × %d targets in %.0f ms",
             len(base_nodes), len(targets), table.compute_ms)
    return table


class TravelCache:
    """Small LRU cache keyed by (conditions, bases, targets) so repeated runs on the same
    scenario (AC-3, each algorithm, comparisons) share identical route-feasibility data."""

    def __init__(self, capacity: int = 8) -> None:
        self._data: OrderedDict[tuple, TravelTable] = OrderedDict()
        self._cap = capacity
        self._lock = threading.Lock()

    def get(self, g: RoadGraph, conditions: RoadConditions, base_nodes: dict[str, int],
            targets: set[int]) -> TravelTable:
        key = (conditions.key(), tuple(sorted(base_nodes.items())), frozenset(targets))
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]
        table = compute_travel_table(g, conditions, base_nodes, targets)
        with self._lock:
            self._data[key] = table
            while len(self._data) > self._cap:
                self._data.popitem(last=False)
        return table

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


travel_cache = TravelCache()
