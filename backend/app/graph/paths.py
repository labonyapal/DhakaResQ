"""A* searches over a ``GameGraph`` with state-dependent edge costs.

Edge cost = ``override.get(e, base[e])`` so a game state's few modified segments are applied
without copying the whole cost array. Heuristics use straight-line distance × the admissible
cost-per-metre lower bound from the objective, so results are exact shortest paths.

These are *subroutines* of the game model (cost-to-go estimates and route options for MAX);
the adversarial decision itself is made by Minimax / Alpha-Beta / MCTS in ``app.search``.
"""

from __future__ import annotations

import heapq
import math

from app.graph.game_graph import GameGraph

INF = math.inf


def reverse_to(gg: GameGraph, dest: int, toward: int, base: list[float], ov: dict[int, float],
               lb_per_m: float) -> tuple[dict[int, float], dict[int, tuple[int, int]]]:
    """Reverse A* from ``dest`` until ``toward`` and all of its out-neighbours are settled.

    Returns (g, succ): g[x] = exact cheapest cost from x to dest for every settled x, and
    succ[x] = (next vertex, edge) on that cheapest path.
    """
    stop = {toward}
    r = 0.0
    for v, _ in gg.out_adj[toward]:
        stop.add(v)
        r = max(r, gg.dist_m(toward, v))
    X, Y = gg.x, gg.y
    tx, ty = X[toward], Y[toward]

    def h(n: int) -> float:  # admissible & consistent w.r.t. every vertex in ``stop``
        d = math.hypot(X[n] - tx, Y[n] - ty) - r
        return d * lb_per_m if d > 0 else 0.0

    g: dict[int, float] = {dest: 0.0}
    succ: dict[int, tuple[int, int]] = {}
    closed: set[int] = set()
    heap = [(h(dest), 0.0, dest)]
    remaining = len(stop)
    in_adj = gg.in_adj
    pop, push = heapq.heappop, heapq.heappush
    while heap and remaining:
        _, gx, x = pop(heap)
        if x in closed:
            continue
        closed.add(x)
        if x in stop:
            remaining -= 1
        for y, e in in_adj[x]:
            if y in closed:
                continue
            c = ov[e] if e in ov else base[e]
            if c == INF:
                continue
            ng = gx + c
            if ng < g.get(y, INF):
                g[y] = ng
                succ[y] = (x, e)
                push(heap, (ng + h(y), ng, y))
    settled = {k: g[k] for k in closed}
    return settled, succ


def follow(succ: dict[int, tuple[int, int]], start: int, dest: int,
           limit: int = 1_000_000) -> tuple[list[int], list[int]]:
    """Node and edge sequence from ``start`` to ``dest`` along successor pointers."""
    nodes, edges = [start], []
    x = start
    while x != dest and len(edges) < limit:
        nx, e = succ[x]
        edges.append(e)
        nodes.append(nx)
        x = nx
    return nodes, edges


def astar(gg: GameGraph, s: int, t: int, base: list[float], ov: dict[int, float],
          lb_per_m: float) -> tuple[float, list[int]]:
    """Forward A*; returns (cost, edge list) or (inf, [])."""
    if s == t:
        return 0.0, []
    X, Y = gg.x, gg.y
    tx, ty = X[t], Y[t]
    g = {s: 0.0}
    pred: dict[int, tuple[int, int]] = {}
    closed: set[int] = set()
    heap = [(math.hypot(X[s] - tx, Y[s] - ty) * lb_per_m, 0.0, s)]
    while heap:
        _, gx, x = heapq.heappop(heap)
        if x in closed:
            continue
        if x == t:
            edges = []
            while x != s:
                p, e = pred[x]
                edges.append(e)
                x = p
            edges.reverse()
            return gx, edges
        closed.add(x)
        for y, e in gg.out_adj[x]:
            c = ov[e] if e in ov else base[e]
            if c == INF or y in closed:
                continue
            ng = gx + c
            if ng < g.get(y, INF):
                g[y] = ng
                pred[y] = (x, e)
                heapq.heappush(heap, (ng + math.hypot(X[y] - tx, Y[y] - ty) * lb_per_m, ng, y))
    return INF, []
