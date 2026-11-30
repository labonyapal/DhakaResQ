"""Shortest-path primitives (binary-heap Dijkstra) over the contracted OSM graph.

Pure Python by design: the target machine's application-control policy blocks SciPy's
compiled extensions, and the contracted graph (~50k vertices) is small enough that one
single-source search takes well under a second.
"""

from __future__ import annotations

import heapq
import math
from array import array
from dataclasses import dataclass

from app.routing.graph import RoadGraph

INF = math.inf


def sssp(g: RoadGraph, source: int, costs: list[float], reverse: bool = False,
         limit: float = INF) -> tuple[array, array]:
    """Single-source shortest travel time.

    Returns (minutes, km) arrays indexed by vertex. With ``reverse=True`` the search runs on
    the transposed graph, i.e. it yields travel time *from every vertex to* ``source``.
    """
    n = g.n_nodes
    dist = array("d", [INF]) * n
    km = array("d", [INF]) * n
    adj = g.in_adj if reverse else g.out_adj
    elen = g.edge_len
    dist[source] = 0.0
    km[source] = 0.0
    heap = [(0.0, source)]
    pop, push = heapq.heappop, heapq.heappush
    while heap:
        d, u = pop(heap)
        if d > dist[u]:
            continue
        if d > limit:
            break
        ku = km[u]
        for v, e in adj[u]:
            c = costs[e]
            if c == INF:
                continue
            nd = d + c
            if nd < dist[v]:
                dist[v] = nd
                km[v] = ku + elen[e] / 1000.0
                push(heap, (nd, v))
    return dist, km


@dataclass
class Path:
    minutes: float
    km: float
    nodes: list[int]
    edges: list[int]

    def coords(self, g: RoadGraph) -> list[tuple[float, float]]:
        pts: list[tuple[float, float]] = []
        for i, e in enumerate(self.edges):
            seg = g.edge_coords(e, forward=(g.edge_u[e] == self.nodes[i]))
            pts.extend(seg if not pts else seg[1:])
        if not pts and self.nodes:
            pts = [(g.lat[self.nodes[0]], g.lon[self.nodes[0]])]
        return pts


def shortest_path(g: RoadGraph, s: int, t: int, costs: list[float]) -> Path | None:
    """Point-to-point Dijkstra with early exit; returns None if ``t`` is unreachable."""
    if s == t:
        return Path(0.0, 0.0, [s], [])
    dist: dict[int, float] = {s: 0.0}
    pred: dict[int, tuple[int, int]] = {}
    heap = [(0.0, s)]
    done: set[int] = set()
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == t:
            break
        for v, e in g.out_adj[u]:
            c = costs[e]
            if c == INF:
                continue
            nd = d + c
            if nd < dist.get(v, INF):
                dist[v] = nd
                pred[v] = (u, e)
                heapq.heappush(heap, (nd, v))
    if t not in done:
        return None
    nodes, edges = [t], []
    x = t
    while x != s:
        u, e = pred[x]
        edges.append(e)
        nodes.append(u)
        x = u
    nodes.reverse()
    edges.reverse()
    km = sum(g.edge_len[e] for e in edges) / 1000.0
    return Path(dist[t], km, nodes, edges)


def alternate_path(g: RoadGraph, s: int, t: int, costs: list[float], best: Path,
                   penalty: float = 2.5, max_overlap: float = 0.7) -> Path | None:
    """Penalty-method alternate route: inflate the best path's edges and search again.

    The alternate is accepted only if it differs materially (shared length ≤ ``max_overlap``).
    Its reported time is recomputed with the *true* (un-penalised) costs.
    """
    if not best.edges:
        return None
    pcosts = list(costs)
    for e in best.edges:
        pcosts[e] = costs[e] * penalty
    alt = shortest_path(g, s, t, pcosts)
    if alt is None:
        return None
    shared = set(best.edges) & set(alt.edges)
    total = sum(g.edge_len[e] for e in alt.edges) or 1.0
    if sum(g.edge_len[e] for e in shared) / total > max_overlap:
        return None
    alt.minutes = sum(costs[e] for e in alt.edges)
    return alt
