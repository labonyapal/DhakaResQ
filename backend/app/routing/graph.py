"""In-memory road graph built from the preprocessed OSM Dhaka network.

The graph is loaded once per process (``get_graph()``) and shared read-only. Scenario-specific
road conditions never mutate it; they are applied as per-edge cost multipliers (see
``conditions.py``) when travel times are computed.
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import threading
from dataclasses import dataclass, field
from pathlib import Path

from app.config import settings

log = logging.getLogger(__name__)

# Simulated emergency-vehicle speeds (km/h) per OSM highway class in urban Dhaka traffic.
# ASSUMPTION documented in docs/REPORT.md §3 – these are modelling parameters, not measurements.
CLASS_SPEED_KMH = {
    "motorway": 50, "motorway_link": 35, "trunk": 35, "trunk_link": 25, "primary": 28,
    "primary_link": 22, "secondary": 24, "secondary_link": 20, "tertiary": 20,
    "tertiary_link": 18, "unclassified": 16, "residential": 14, "living_street": 10,
    "service": 10,
}
MAJOR_CLASSES = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
                 "secondary", "secondary_link"}

_GRID = 0.005  # ~550 m spatial-index cells


@dataclass
class RoadGraph:
    meta: dict
    classes: list[str]
    lat: list[float]
    lon: list[float]
    osm_id: list[int]
    edge_u: list[int]
    edge_v: list[int]
    edge_len: list[float]
    edge_cls: list[int]
    edge_oneway: list[int]
    edge_geom: list[list[int]]
    edge_name: list[str]
    # adjacency: node -> list of (neighbor, edge_id)
    out_adj: list[list[tuple[int, int]]] = field(default_factory=list)
    in_adj: list[list[tuple[int, int]]] = field(default_factory=list)
    base_minutes: list[float] = field(default_factory=list)
    in_main_scc: list[bool] = field(default_factory=list)
    main_scc_size: int = 0
    _grid: dict[tuple[int, int], list[int]] = field(default_factory=dict)

    @property
    def n_nodes(self) -> int:
        return len(self.lat)

    @property
    def n_edges(self) -> int:
        return len(self.edge_u)

    # ------------------------------------------------------------------ construction
    def _build(self) -> None:
        n = self.n_nodes
        self.out_adj = [[] for _ in range(n)]
        self.in_adj = [[] for _ in range(n)]
        self.base_minutes = []
        for e in range(self.n_edges):
            u, v = self.edge_u[e], self.edge_v[e]
            self.out_adj[u].append((v, e))
            self.in_adj[v].append((u, e))
            if not self.edge_oneway[e]:
                self.out_adj[v].append((u, e))
                self.in_adj[u].append((v, e))
            speed = CLASS_SPEED_KMH[self.classes[self.edge_cls[e]]]
            self.base_minutes.append(self.edge_len[e] / 1000.0 / speed * 60.0)
        self._compute_main_scc()
        for i in range(n):
            if self.in_main_scc[i]:
                key = (int(self.lat[i] / _GRID), int(self.lon[i] / _GRID))
                self._grid.setdefault(key, []).append(i)

    def _compute_main_scc(self) -> None:
        """Kosaraju (iterative). Locations are snapped only to the largest SCC so every
        snapped point is mutually reachable when no roads are closed."""
        n = self.n_nodes
        seen = [False] * n
        order: list[int] = []
        for s in range(n):
            if seen[s]:
                continue
            seen[s] = True
            stack = [(s, iter(self.out_adj[s]))]
            while stack:
                node, it = stack[-1]
                nxt = next(it, None)
                if nxt is None:
                    stack.pop()
                    order.append(node)
                elif not seen[nxt[0]]:
                    seen[nxt[0]] = True
                    stack.append((nxt[0], iter(self.out_adj[nxt[0]])))
        comp = [-1] * n
        sizes: list[int] = []
        for s in reversed(order):
            if comp[s] != -1:
                continue
            cid = len(sizes)
            comp[s] = cid
            stack2 = [s]
            size = 0
            while stack2:
                x = stack2.pop()
                size += 1
                for y, _ in self.in_adj[x]:
                    if comp[y] == -1:
                        comp[y] = cid
                        stack2.append(y)
            sizes.append(size)
        main = max(range(len(sizes)), key=sizes.__getitem__)
        self.in_main_scc = [c == main for c in comp]
        self.main_scc_size = sizes[main]

    # ------------------------------------------------------------------ queries
    def nearest_node(self, lat: float, lon: float, max_rings: int = 6) -> int:
        """Nearest vertex in the main strongly connected component (grid spatial index)."""
        ci, cj = int(lat / _GRID), int(lon / _GRID)
        best, best_d = -1, math.inf
        for ring in range(max_rings + 1):
            for di in range(-ring, ring + 1):
                for dj in range(-ring, ring + 1):
                    if max(abs(di), abs(dj)) != ring:
                        continue
                    for i in self._grid.get((ci + di, cj + dj), ()):
                        d = (self.lat[i] - lat) ** 2 + ((self.lon[i] - lon) * 0.915) ** 2
                        if d < best_d:
                            best, best_d = i, d
            if best >= 0 and ring >= 1:
                break
        if best < 0:
            raise ValueError(f"No road-network node near ({lat:.5f}, {lon:.5f})")
        return best

    def edge_coords(self, e: int, forward: bool = True) -> list[tuple[float, float]]:
        """Full polyline of edge ``e`` as (lat, lon) pairs, oriented u→v if forward."""
        g = self.edge_geom[e]
        pts = [(self.lat[self.edge_u[e]], self.lon[self.edge_u[e]])]
        pts.extend((g[k] / 1e6, g[k + 1] / 1e6) for k in range(0, len(g), 2))
        pts.append((self.lat[self.edge_v[e]], self.lon[self.edge_v[e]]))
        return pts if forward else pts[::-1]

    def edge_midpoint(self, e: int) -> tuple[float, float]:
        u, v = self.edge_u[e], self.edge_v[e]
        return ((self.lat[u] + self.lat[v]) / 2, (self.lon[u] + self.lon[v]) / 2)

    def edges_near(self, lat: float, lon: float, radius_m: float) -> list[int]:
        """Edges whose midpoint lies within ``radius_m`` of a point (used for flood zones)."""
        out = []
        dlat = radius_m / 111_320.0
        dlon = radius_m / (111_320.0 * math.cos(math.radians(lat)))
        for e in range(self.n_edges):
            mla, mlo = self.edge_midpoint(e)
            if abs(mla - lat) <= dlat and abs(mlo - lon) <= dlon:
                if ((mla - lat) / dlat) ** 2 + ((mlo - lon) / dlon) ** 2 <= 1.0:
                    out.append(e)
        return out


def load_graph(path: Path) -> RoadGraph:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        raw = json.load(fh)
    g = RoadGraph(
        meta=raw["meta"], classes=raw["classes"],
        lat=[x / 1e6 for x in raw["node_lat"]], lon=[x / 1e6 for x in raw["node_lon"]],
        osm_id=raw["node_osm_id"], edge_u=raw["edge_u"], edge_v=raw["edge_v"],
        edge_len=raw["edge_len"], edge_cls=raw["edge_cls"], edge_oneway=raw["edge_oneway"],
        edge_geom=raw["edge_geom"], edge_name=raw["edge_name"],
    )
    g._build()
    log.info("Road graph loaded: %d vertices, %d edges, main SCC %d",
             g.n_nodes, g.n_edges, g.main_scc_size)
    return g


_graph: RoadGraph | None = None
_lock = threading.Lock()


def get_graph() -> RoadGraph:
    global _graph
    if _graph is None:
        with _lock:
            if _graph is None:
                _graph = load_graph(settings.data_dir / "osm" / "dhaka_graph.json.gz")
    return _graph
