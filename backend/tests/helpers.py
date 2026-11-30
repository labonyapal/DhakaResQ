"""Small hand-verifiable CSP fixtures (no database, no OSM graph)."""

from __future__ import annotations

from app.csp.builder import build_problem
from app.csp.model import (
    BuildConfig, CSPProblem, IncidentSpec, Slot, SlotRequirement, Unit, ValueInfo,
)


def unit(code, rtype="ambulance", base="B1", caps=("BLS",), capacity=1, team=0, state="available"):
    return Unit(code, rtype, base, frozenset(caps), capacity, team, state, 10.0, 1.0)


def req(rtype="ambulance", caps=(), min_capacity=1, persons=0, allow_joint=True):
    return SlotRequirement(rtype, frozenset(caps), min_capacity, persons, allow_joint)


def incident(code, slots, priority="emergency", t=0.0, node=1, service=30.0, window=60.0):
    return IncidentSpec(code, "medical", priority, t, node, service, window, slots)


def table(minutes: dict[tuple[str, int], float]):
    """travel/back functions from {(base, node): minutes}; km = minutes/2."""
    def travel(base, node):
        m = minutes.get((base, node))
        return None if m is None else (m, m / 2)

    def back(base, node):
        return minutes.get((base, node))
    return travel, back


def build(incidents, units, minutes, **cfg):
    travel, back = table(minutes)
    return build_problem(incidents, units, travel, back, BuildConfig(**cfg)), travel, back


def manual_problem(domains: list[list[tuple]], strict: bool = True,
                   travel: dict[str, float] | None = None) -> CSPProblem:
    """Problem built directly from value lists; every slot is its own incident and every
    busy interval overlaps (all incidents at t=0, long service)."""
    travel = travel or {}
    slots, incs, units, intervals = [], {}, {}, {}
    for i, dom in enumerate(domains):
        code = f"I{i}"
        r = req()
        incs[code] = incident(code, [r])
        s = Slot(idx=i, id=f"{code}/AMB1", incident=code, k=0, req=r, priority="emergency",
                 rank=i, weight=1)
        s.domain0 = [tuple(v) for v in dom]
        s.units0 = frozenset(u for v in s.domain0 for u in v)
        s.info = {v: ValueInfo(sum(travel.get(u, 1.0) for u in v), 1.0, 1.0) for v in s.domain0}
        for u in s.units0:
            units.setdefault(u, unit(u))
            intervals[(u, code)] = (0.0, 100.0)
        slots.append(s)
    return CSPProblem(slots, incs, units, intervals, BuildConfig(allow_partial=not strict))
