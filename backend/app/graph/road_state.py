"""Road attributes, ACTUAL vs REPORTED road state.

Every road segment carries five attributes (all SIMULATED – OpenStreetMap provides geometry only;
it does not provide live traffic, waterlogging, damage, safety or blockage information):

=============  =======  ===========================================================
attribute      range    meaning / direction
=============  =======  ===========================================================
congestion     0–100    higher = worse traffic
waterlogging   0–100    higher = deeper / more extensive water on the road
damage         0–100    higher = worse road surface / structural condition
safety         0–100    higher = SAFER (inverse direction to the three above)
blocked        bool     True = closed; never traversable
=============  =======  ===========================================================

Two layers are maintained separately:

* ACTUAL   – the real condition of each segment in the simulation.
* REPORTED – the information the Emergency Coordinator receives.

Both start equal (all reports accurate). A layer is ``base`` + a small copy-on-write dict of
per-edge overrides held in each game state, so misinformation changes only the REPORTED
overrides and can never silently overwrite the ACTUAL data.
"""

from __future__ import annotations

import math
import random
import zlib
from dataclasses import dataclass
from typing import NamedTuple

from app.graph.game_graph import GameGraph

ATTRIBUTES = ("congestion", "waterlogging", "damage", "safety")


class Cond(NamedTuple):
    """Condition of one road segment (one layer)."""
    c: int  # congestion   0–100, higher worse
    w: int  # waterlogging 0–100, higher worse
    d: int  # damage       0–100, higher worse
    s: int  # safety       0–100, higher SAFER
    blocked: bool = False

    def as_dict(self) -> dict:
        return {"congestion": self.c, "waterlogging": self.w, "damage": self.d,
                "safety": self.s, "blocked": self.blocked}


def clip(v: float) -> int:
    return int(max(0, min(100, round(v))))


@dataclass(frozen=True)
class ConditionProfile:
    """Seeded generator settings for one baseline road-condition profile."""
    key: str
    label: str
    congestion_offset: float = 0.0
    traffic_hotspots: tuple[int, int] = (2, 4)
    hotspot_intensity: tuple[float, float] = (20, 35)
    rain_zones: tuple[int, int] = (0, 1)
    rain_intensity: tuple[float, float] = (15, 30)
    damage_zones: tuple[int, int] = (1, 2)
    damage_intensity: tuple[float, float] = (30, 55)
    unsafe_zones: tuple[int, int] = (1, 2)
    unsafe_intensity: tuple[float, float] = (30, 50)


PROFILES: dict[str, ConditionProfile] = {
    "normal": ConditionProfile("normal", "Normal traffic"),
    "heavy_traffic": ConditionProfile("heavy_traffic", "Heavy traffic", congestion_offset=18,
                                      traffic_hotspots=(4, 7), hotspot_intensity=(22, 38)),
    "heavy_rain": ConditionProfile("heavy_rain", "Heavy rainfall / waterlogging",
                                   congestion_offset=10, rain_zones=(4, 7),
                                   rain_intensity=(55, 90), damage_zones=(2, 3)),
    "unsafe": ConditionProfile("unsafe", "Normal traffic with low-safety pockets",
                               unsafe_zones=(3, 5), unsafe_intensity=(45, 70)),
    "combined": ConditionProfile("combined", "Heavy traffic + rainfall + unsafe pockets",
                                 congestion_offset=14, traffic_hotspots=(4, 6),
                                 hotspot_intensity=(25, 40), rain_zones=(3, 5),
                                 rain_intensity=(45, 80), damage_zones=(2, 3),
                                 unsafe_zones=(2, 4), unsafe_intensity=(40, 65)),
}

_CLASS_CONGESTION = {
    "motorway": 40, "motorway_link": 35, "trunk": 45, "trunk_link": 38, "primary": 45,
    "primary_link": 38, "secondary": 38, "secondary_link": 32, "tertiary": 30,
    "tertiary_link": 26, "unclassified": 22, "residential": 18, "living_street": 12,
    "service": 12,
}


@dataclass
class BaseConditions:
    """Initial per-edge attributes for one graph + profile + seed (ACTUAL == REPORTED at t0)."""
    profile: str
    seed: int
    c: list[int]
    w: list[int]
    d: list[int]
    s: list[int]

    def cond(self, e: int) -> Cond:
        return Cond(self.c[e], self.w[e], self.d[e], self.s[e], False)


def _blobs(rng: random.Random, gg: GameGraph, count: tuple[int, int],
           intensity: tuple[float, float], extent_m: float,
           pool: list[int]) -> list[tuple[float, float, float, float]]:
    """Random circular zones (x, y, radius_m, intensity) centred on random road segments."""
    out = []
    for _ in range(rng.randint(*count)):
        e = pool[rng.randrange(len(pool))]
        u, v = gg.eu[e], gg.ev[e]
        r = max(150.0, min(900.0, extent_m * rng.uniform(0.07, 0.16)))
        out.append(((gg.x[u] + gg.x[v]) / 2, (gg.y[u] + gg.y[v]) / 2, r, rng.uniform(*intensity)))
    return out


def _field(blobs, x: float, y: float) -> float:
    total = 0.0
    for bx, by, r, k in blobs:
        d2 = (x - bx) ** 2 + (y - by) ** 2
        if d2 < 9 * r * r:
            total += k * math.exp(-d2 / (2 * r * r))
    return total


def _focus_area(gg: GameGraph, focus: tuple[int, int] | None) -> tuple[list[int], float]:
    """Segments in the operating area of an experiment: the box around source & destination
    (plus a margin of 35 % of their distance, at least 600 m). Zones (jams, flooding, damage,
    unsafe pockets) are centred there so they are relevant to the routing decision."""
    all_edges = list(range(gg.n_edges))
    if focus is None:
        return all_edges, max(300.0, math.hypot(max(gg.x) - min(gg.x), max(gg.y) - min(gg.y)))
    a, b = focus
    d = math.hypot(gg.x[a] - gg.x[b], gg.y[a] - gg.y[b])
    m = max(600.0, 0.35 * d)
    x0, x1 = min(gg.x[a], gg.x[b]) - m, max(gg.x[a], gg.x[b]) + m
    y0, y1 = min(gg.y[a], gg.y[b]) - m, max(gg.y[a], gg.y[b]) + m
    pool = [e for e in all_edges
            if x0 <= (gg.x[gg.eu[e]] + gg.x[gg.ev[e]]) / 2 <= x1
            and y0 <= (gg.y[gg.eu[e]] + gg.y[gg.ev[e]]) / 2 <= y1]
    return (pool or all_edges), max(300.0, math.hypot(x1 - x0, y1 - y0))


def generate_base(gg: GameGraph, profile_key: str, seed: int,
                  focus: tuple[int, int] | None = None) -> BaseConditions:
    """Deterministic simulated attributes for every road segment of ``gg``.

    ``focus`` = (source, destination): zones are placed in the experiment's operating area."""
    prof = PROFILES[profile_key]
    rng = random.Random(seed * 1_000_003 + zlib.crc32(profile_key.encode()))
    pool, extent = _focus_area(gg, focus)
    hot = _blobs(rng, gg, prof.traffic_hotspots, prof.hotspot_intensity, extent, pool)
    rain = _blobs(rng, gg, prof.rain_zones, prof.rain_intensity, extent, pool)
    dmg = _blobs(rng, gg, prof.damage_zones, prof.damage_intensity, extent, pool)
    unsafe = _blobs(rng, gg, prof.unsafe_zones, prof.unsafe_intensity, extent, pool)
    C, W, D, S = [], [], [], []
    for e in range(gg.n_edges):
        u, v = gg.eu[e], gg.ev[e]
        x, y = (gg.x[u] + gg.x[v]) / 2, (gg.y[u] + gg.y[v]) / 2
        C.append(clip(_CLASS_CONGESTION.get(gg.ecls[e], 20) + prof.congestion_offset
                      + rng.gauss(0, 8) + _field(hot, x, y)))
        W.append(clip(_field(rain, x, y) + rng.uniform(0, 4)))
        D.append(clip(rng.uniform(0, 14) + _field(dmg, x, y)))
        S.append(clip(88 - rng.uniform(0, 12) - _field(unsafe, x, y)))
    return BaseConditions(profile_key, seed, C, W, D, S)


def layer_cond(base: BaseConditions, overrides: dict[int, Cond], e: int) -> Cond:
    oc = overrides.get(e)
    return oc if oc is not None else base.cond(e)


def misreported(actual: Cond, reported: Cond) -> list[str]:
    """Attributes whose REPORTED value differs from the ACTUAL value."""
    out = []
    if actual.c != reported.c:
        out.append("congestion")
    if actual.w != reported.w:
        out.append("waterlogging")
    if actual.d != reported.d:
        out.append("damage")
    if actual.s != reported.s:
        out.append("safety")
    if actual.blocked != reported.blocked:
        out.append("blocked")
    return out
