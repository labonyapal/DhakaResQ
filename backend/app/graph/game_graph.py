"""Game graphs: the full Dhaka OSM graph and benchmark subsets extracted from it.

A ``GameGraph`` is a compact, local-index view of (part of) the Assignment 2 ``RoadGraph``.
Every vertex/edge keeps a link to its global id, so edge geometry is drawn from the real OSM
polylines and every benchmark subset is traceable to the actual road network.

* ``full``     – all 49,721 contracted vertices / 64,951 road segments (159,843 raw OSM nodes).
* ``bench-N``  – a compact, strongly-connected neighbourhood of central Dhaka grown from a fixed
                 seed point until its largest SCC holds at least N vertices (see ``extract``).
                 These are SUBSETS for benchmarking and are never presented as the full network.
"""

from __future__ import annotations

import heapq
import json
import math
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.routing.graph import CLASS_SPEED_KMH, MAJOR_CLASSES, RoadGraph, get_graph

BENCHMARK_DIR: Path = settings.data_dir / "benchmarks"
GRAPH_DIR: Path = BENCHMARK_DIR / "graphs"
# Seed point for benchmark subsets: central Dhaka (Shahbagh / Kawran Bazar area).
SUBSET_CENTER = (23.7480, 90.3930)
BENCHMARK_SIZES = (200, 500, 1000, 3000, 10000)
# Default fixed source/destination for the FULL graph (Farmgate → Gulshan-1, ~5 km by road).
FULL_DEFAULT_ENDPOINTS = ((23.7571, 90.3897), (23.7807, 90.4163))
MAX_SPEED_KMH = max(CLASS_SPEED_KMH.values())
_M_PER_DEG = 111_320.0


@dataclass
class GameGraph:
    name: str
    kind: str  # "full" | "benchmark" | "synthetic"
    lat: list[float]
    lon: list[float]
    eu: list[int]
    ev: list[int]
    elen: list[float]  # metres (road-edge length along the OSM geometry)
    espeed: list[float]  # free-flow km/h for the OSM highway class
    ecls: list[str]
    ename: list[str]
    oneway: list[int]
    parent: RoadGraph | None = None
    gnode: list[int] | None = None  # local vertex -> global RoadGraph vertex
    gedge: list[int] | None = None  # local edge   -> global RoadGraph edge
    source: int = 0
    target: int = 0
    description: str = ""
    out_adj: list[list[tuple[int, int]]] = field(default_factory=list)
    in_adj: list[list[tuple[int, int]]] = field(default_factory=list)
    x: list[float] = field(default_factory=list)  # local metric projection (m)
    y: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        n = len(self.lat)
        self.out_adj = [[] for _ in range(n)]
        self.in_adj = [[] for _ in range(n)]
        for e in range(len(self.eu)):
            u, v = self.eu[e], self.ev[e]
            self.out_adj[u].append((v, e))
            self.in_adj[v].append((u, e))
            if not self.oneway[e]:
                self.out_adj[v].append((u, e))
                self.in_adj[u].append((v, e))
        lat0 = sum(self.lat) / n if n else 0.0
        kx = _M_PER_DEG * math.cos(math.radians(lat0))
        self.x = [lo * kx for lo in self.lon]
        self.y = [la * _M_PER_DEG for la in self.lat]

    # ------------------------------------------------------------------ basic properties
    @property
    def n_nodes(self) -> int:
        return len(self.lat)

    @property
    def n_edges(self) -> int:
        """Road segments (a two-way street counts once)."""
        return len(self.eu)

    @property
    def n_arcs(self) -> int:
        """Directed arcs available for traversal."""
        return sum(1 if o else 2 for o in self.oneway)

    def other_end(self, e: int, node: int) -> int:
        return self.ev[e] if self.eu[e] == node else self.eu[e]

    def dist_m(self, a: int, b: int) -> float:
        """Straight-line distance; a lower bound of any road distance between a and b."""
        return math.hypot(self.x[a] - self.x[b], self.y[a] - self.y[b])

    def edge_coords(self, e: int, from_node: int | None = None) -> list[list[float]]:
        """Polyline of edge ``e`` (real OSM geometry when available), oriented from ``from_node``."""
        if self.parent is not None and self.gedge is not None:
            pts = [[round(a, 5), round(b, 5)] for a, b in self.parent.edge_coords(self.gedge[e])]
        else:
            u, v = self.eu[e], self.ev[e]
            pts = [[self.lat[u], self.lon[u]], [self.lat[v], self.lon[v]]]
        if from_node is not None and from_node == self.ev[e] and from_node != self.eu[e]:
            pts.reverse()
        return pts

    def path_coords(self, start: int, edges: list[int] | tuple[int, ...]) -> list[list[float]]:
        pts: list[list[float]] = []
        node = start
        for e in edges:
            seg = self.edge_coords(e, node)
            pts.extend(seg if not pts else seg[1:])
            node = self.other_end(e, node)
        if not pts:
            pts = [[self.lat[start], self.lon[start]]]
        return pts

    def is_junction(self, i: int) -> bool:
        """An intersection with >= 3 distinct neighbouring vertices (in the main SCC for the
        full graph) - used for source/destination so MAX has real route choices."""
        if self.kind == "full" and self.parent is not None and not self.parent.in_main_scc[i]:
            return False
        nb = {v for v, _ in self.out_adj[i]} | {v for v, _ in self.in_adj[i]}
        return len(nb) >= 3 and len(self.out_adj[i]) >= 2

    def on_major_road(self, i: int) -> bool:
        return any(self.ecls[e] in MAJOR_CLASSES for _, e in self.out_adj[i])

    def nearest(self, lat: float, lon: float, junction: bool = True, major: bool = False) -> int:
        """Nearest vertex (optionally restricted to junctions / main roads) by linear scan."""
        best, best_d = -1, math.inf
        k = math.cos(math.radians(lat))
        for i in range(self.n_nodes):
            d = (self.lat[i] - lat) ** 2 + ((self.lon[i] - lon) * k) ** 2
            if d < best_d and (not junction or self.is_junction(i)) and (
                    not major or self.on_major_road(i)):
                best, best_d = i, d
        if best < 0:
            raise ValueError("no suitable vertex")
        return best

    def bbox(self) -> list[float]:
        return [min(self.lat), min(self.lon), max(self.lat), max(self.lon)]

    def info(self) -> dict:
        return {
            "name": self.name, "kind": self.kind, "nodes": self.n_nodes, "edges": self.n_edges,
            "arcs": self.n_arcs, "source": self.source, "target": self.target,
            "source_latlon": [self.lat[self.source], self.lon[self.source]],
            "target_latlon": [self.lat[self.target], self.lon[self.target]],
            "bbox": self.bbox(), "description": self.description,
            "is_full_network": self.kind == "full",
        }


# ---------------------------------------------------------------------- construction helpers
def from_road_graph(g: RoadGraph, vertices: list[int] | None, name: str, kind: str,
                    description: str) -> GameGraph:
    """Induced sub-graph of ``g`` on ``vertices`` (``None`` = the whole graph)."""
    if vertices is None:
        local = list(range(g.n_nodes))
        index = None
    else:
        local = list(vertices)
        index = {v: i for i, v in enumerate(local)}
    eu, ev, elen, espeed, ecls, ename, oneway, gedge = [], [], [], [], [], [], [], []
    for e in range(g.n_edges):
        u, v = g.edge_u[e], g.edge_v[e]
        if index is not None:
            if u not in index or v not in index:
                continue
            u, v = index[u], index[v]
        if u == v:
            continue
        cls = g.classes[g.edge_cls[e]]
        eu.append(u)
        ev.append(v)
        elen.append(g.edge_len[e])
        espeed.append(float(CLASS_SPEED_KMH[cls]))
        ecls.append(cls)
        ename.append(g.edge_name[e])
        oneway.append(g.edge_oneway[e])
        gedge.append(e)
    return GameGraph(name=name, kind=kind, lat=[g.lat[v] for v in local],
                     lon=[g.lon[v] for v in local], eu=eu, ev=ev, elen=elen, espeed=espeed,
                     ecls=ecls, ename=ename, oneway=oneway, parent=g, gnode=local, gedge=gedge,
                     description=description)


def largest_scc(n: int, out_adj: list[list[tuple[int, int]]],
                in_adj: list[list[tuple[int, int]]]) -> list[int]:
    """Kosaraju (iterative); returns the vertices of the largest strongly connected component."""
    seen = [False] * n
    order: list[int] = []
    for s in range(n):
        if seen[s]:
            continue
        seen[s] = True
        stack = [(s, iter(out_adj[s]))]
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                stack.pop()
                order.append(node)
            elif not seen[nxt[0]]:
                seen[nxt[0]] = True
                stack.append((nxt[0], iter(out_adj[nxt[0]])))
    comp = [-1] * n
    members: list[list[int]] = []
    for s in reversed(order):
        if comp[s] != -1:
            continue
        cid = len(members)
        comp[s] = cid
        cur = [s]
        st = [s]
        while st:
            x = st.pop()
            for y, _ in in_adj[x]:
                if comp[y] == -1:
                    comp[y] = cid
                    cur.append(y)
                    st.append(y)
        members.append(cur)
    return max(members, key=len) if members else []


def _undirected_lengths(gg: GameGraph, start: int) -> list[float]:
    dist = [math.inf] * gg.n_nodes
    dist[start] = 0.0
    heap = [(0.0, start)]
    while heap:
        d, u = heapq.heappop(heap)
        if d > dist[u]:
            continue
        for v, e in gg.out_adj[u] + gg.in_adj[u]:
            nd = d + gg.elen[e]
            if nd < dist[v]:
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return dist


def _far_pair(gg: GameGraph, start: int) -> tuple[int, int]:
    """Double sweep on road length: a far-apart, fixed source/destination pair."""
    d0 = _undirected_lengths(gg, start)
    ok = [i for i in range(gg.n_nodes) if gg.is_junction(i)]
    a = max((i for i in ok if d0[i] < math.inf), key=d0.__getitem__)
    d1 = _undirected_lengths(gg, a)
    b = max((i for i in ok if d1[i] < math.inf), key=d1.__getitem__)
    return a, b


def extract(g: RoadGraph, target_n: int, center: tuple[float, float] = SUBSET_CENTER) -> dict:
    """Grow a compact neighbourhood (by road distance, ignoring direction) around ``center``
    until the largest strongly connected component of the induced subgraph has ≥ target_n
    vertices. Returns a JSON-serialisable record of the subset (global vertex ids)."""
    start = g.nearest_node(*center)
    # undirected Dijkstra order by road length from the seed point
    dist = {start: 0.0}
    order: list[int] = []
    heap = [(0.0, start)]
    done: set[int] = set()
    budget = int(target_n * 1.6) + 50
    while heap and len(order) < budget:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if g.in_main_scc[u]:
            order.append(u)
        for v, e in g.out_adj[u] + g.in_adj[u]:
            nd = d + g.edge_len[e]
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    m = target_n
    while True:
        sub = from_road_graph(g, order[:m], "tmp", "benchmark", "")
        comp = largest_scc(sub.n_nodes, sub.out_adj, sub.in_adj)
        if len(comp) >= target_n or m >= len(order):
            break
        m = min(len(order), int(m * 1.03) + 1)
    vertices = sorted(sub.gnode[i] for i in comp)
    gg = from_road_graph(g, vertices, f"bench-{target_n}", "benchmark", "")
    seed_local = gg.nearest(*center, junction=False)
    s, t = _far_pair(gg, seed_local)
    return {
        "name": f"bench-{target_n}",
        "kind": "benchmark",
        "target_size": target_n,
        "nodes": gg.n_nodes,
        "edges": gg.n_edges,
        "arcs": gg.n_arcs,
        "method": ("Compact neighbourhood of the Dhaka OSM routing graph grown by undirected road "
                   "distance from a fixed seed point, restricted to its largest strongly "
                   "connected component. A SUBSET for benchmarking – not the full network."),
        "seed_point": list(center),
        "source_global": gg.gnode[s],
        "target_global": gg.gnode[t],
        "vertices": vertices,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def save_subset(rec: dict) -> Path:
    GRAPH_DIR.mkdir(parents=True, exist_ok=True)
    path = GRAPH_DIR / f"{rec['name']}.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, separators=(",", ":"))
    return path


def build_benchmark_graphs(sizes=BENCHMARK_SIZES) -> list[dict]:
    g = get_graph()
    out = []
    for n in sizes:
        rec = extract(g, n)
        save_subset(rec)
        out.append({k: v for k, v in rec.items() if k != "vertices"})
    return out


# ---------------------------------------------------------------------- registry (lazy)
_cache: dict[str, GameGraph] = {}
_lock = threading.Lock()


def available_graphs() -> list[dict]:
    """Graphs that can be loaded (full + stored benchmark subsets), without loading them."""
    g = get_graph()
    items = [{"name": "full", "kind": "full", "nodes": g.n_nodes, "edges": g.n_edges,
              "raw_osm_nodes": g.meta.get("raw_osm_nodes"), "is_full_network": True,
              "loaded": "full" in _cache}]
    if GRAPH_DIR.exists():
        recs = []
        for p in GRAPH_DIR.glob("bench-*.json"):
            with open(p, encoding="utf-8") as fh:
                rec = json.load(fh)
            recs.append({"name": rec["name"], "kind": "benchmark", "nodes": rec["nodes"],
                         "edges": rec["edges"], "is_full_network": False,
                         "loaded": rec["name"] in _cache})
        items.extend(sorted(recs, key=lambda r: r["nodes"]))
    return items


def loaded_graph_names() -> list[str]:
    return sorted(_cache)


def load_game_graph(name: str) -> GameGraph:
    with _lock:
        if name in _cache:
            return _cache[name]
        g = get_graph()
        if name == "full":
            gg = from_road_graph(
                g, None, "full", "full",
                f"Full Dhaka OSM routing graph: {g.n_nodes:,} vertices, {g.n_edges:,} road "
                f"segments (contracted from {g.meta.get('raw_osm_nodes', 0):,} raw OSM nodes).")
            (a, b) = FULL_DEFAULT_ENDPOINTS
            gg.source, gg.target = gg.nearest(*a, major=True), gg.nearest(*b, major=True)
        else:
            path = GRAPH_DIR / f"{name}.json"
            if not path.exists():
                raise KeyError(name)
            with open(path, encoding="utf-8") as fh:
                rec = json.load(fh)
            gg = from_road_graph(g, rec["vertices"], rec["name"], "benchmark",
                                 f"Benchmark SUBSET of the Dhaka OSM graph: {rec['nodes']:,} "
                                 f"vertices, {rec['edges']:,} road segments. Not the full network.")
            idx = {v: i for i, v in enumerate(gg.gnode)}
            gg.source, gg.target = idx[rec["source_global"]], idx[rec["target_global"]]
        _cache[name] = gg
        return gg
