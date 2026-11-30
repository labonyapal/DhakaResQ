"""Formal CSP model (X, D, C) for emergency resource allocation.

Representation (used identically by AC-3, Backtracking, CBJ, Min-Conflicts and the validator):

X  – one variable per (incident i, required slot k), class ``Slot``.
D  – values are tuples of resource-unit codes:
        ("AMB-HSP03-1",)                   a single unit
        ("RT-RSC01-2", "RT-RSC05-1")       joint deployment of two 5-person rescue teams
        ()                                 UNASSIGNED (⊥) – slot left unserved (penalised)
     ``Slot.domain0`` holds the unary-consistent real values (type, capability, capacity,
     availability, road accessibility, deadline). ⊥ is appended when partial allocation is on.
C  – binary constraints, evaluated by ``CSPProblem.compatible``:
        * no-overlap: two values sharing a unit whose busy intervals overlap conflict
          (this also enforces distinct units within one incident);
        * priority precedence: a slot of a strictly lower priority class may not hold a unit
          that a higher-priority slot could use (overlapping interval) while that
          higher-priority slot is ⊥ (scarce units go to critical incidents first).
     global constraint: optional budget Σ cost ≤ B (checked during search / validation).
Objective (soft, lexicographic): minimise Σ weight(⊥ slots) where weights make
super-emergency ≻ emergency ≻ less-urgent strictly; then minimise total travel minutes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

Value = tuple[str, ...]
UNASSIGNED: Value = ()

PRIORITIES = ("super_emergency", "emergency", "less_urgent")
PRIORITY_ORDER = {p: i for i, p in enumerate(PRIORITIES)}


@dataclass(frozen=True)
class Unit:
    code: str
    rtype: str  # ambulance | fire | rescue
    base_id: str
    capabilities: frozenset[str]
    capacity: int = 1  # ambulance patient capacity
    team_size: int = 0  # rescue team persons
    state: str = "available"
    cost_base: float = 10.0
    cost_per_km: float = 1.0


@dataclass(frozen=True)
class SlotRequirement:
    rtype: str
    capabilities: frozenset[str] = frozenset()
    min_capacity: int = 1
    persons: int = 0  # rescue slots: required people (one team, or two teams if joint)
    allow_joint: bool = True


@dataclass
class IncidentSpec:
    code: str
    category: str
    priority: str
    t_minutes: float  # simulation time the incident is reported/dispatched
    node: int  # road-graph vertex
    service_minutes: float
    window_minutes: float  # response deadline for this priority
    slots: list[SlotRequirement]


@dataclass
class ValueInfo:
    travel_min: float  # arrival time of the slowest unit in the value (incl. turnout)
    km: float  # total route km of all units in the value
    cost: float


@dataclass
class Slot:
    idx: int
    id: str
    incident: str
    k: int
    req: SlotRequirement
    priority: str
    rank: int = 0  # 0 = most important (priority, then report time, then id)
    weight: int = 1
    domain0: list[Value] = field(default_factory=list)  # real values only, best-first
    units0: frozenset[str] = frozenset()
    info: dict[Value, ValueInfo] = field(default_factory=dict)
    eliminated: dict[str, int] = field(default_factory=dict)  # reason → #units removed


@dataclass
class BuildConfig:
    turnout_minutes: float = 2.0
    max_domain: int = 24
    allow_partial: bool = True
    joint_rescue: bool = True
    budget: float | None = None


class CSPProblem:
    def __init__(self, slots: list[Slot], incidents: dict[str, IncidentSpec],
                 units: dict[str, Unit], intervals: dict[tuple[str, str], tuple[float, float]],
                 config: BuildConfig) -> None:
        self.slots = slots
        self.incidents = incidents
        self.units = units
        self.intervals = intervals
        self.config = config
        self.allow_partial = config.allow_partial
        self.budget = config.budget
        self.n = len(slots)
        self.checks = 0
        self.unit_vars: dict[str, list[int]] = {}
        for s in slots:
            for r in s.units0:
                self.unit_vars.setdefault(r, []).append(s.idx)
        self.neighbors: list[set[int]] = [set() for _ in slots]
        self._build_neighbors()
        self.degree = [len(nb) for nb in self.neighbors]

    # ------------------------------------------------------------------ structure
    def _build_neighbors(self) -> None:
        """Two slots are constrained iff they can both use some unit in overlapping intervals."""
        for r, vars_ in self.unit_vars.items():
            spans = sorted(
                (self.intervals[(r, self.slots[v].incident)] + (v,) for v in vars_),
            )
            active: list[tuple[float, int]] = []  # (end, var)
            for start, end, v in spans:
                active = [(e, w) for e, w in active if e > start]
                for _, w in active:
                    self.neighbors[v].add(w)
                    self.neighbors[w].add(v)
                active.append((end, v))

    def initial_domains(self) -> list[list[Value]]:
        tail = [UNASSIGNED] if self.allow_partial else []
        return [list(s.domain0) + tail for s in self.slots]

    # ------------------------------------------------------------------ constraints
    def overlap(self, r: str, inc_a: str, inc_b: str) -> bool:
        if inc_a == inc_b:
            return True
        sa, ea = self.intervals[(r, inc_a)]
        sb, eb = self.intervals[(r, inc_b)]
        return sa < eb and sb < ea

    def compatible(self, i: int, vi: Value, j: int, vj: Value) -> bool:
        """Binary constraint C(i,j). Counts one constraint check."""
        self.checks += 1
        si, sj = self.slots[i], self.slots[j]
        if vi and vj:
            for r in vi:
                if r in vj and self.overlap(r, si.incident, sj.incident):
                    return False
            return True
        if not vi and not vj:
            return True
        # exactly one is ⊥ → priority-precedence constraint (only across priority classes)
        if vi:
            hi, lo, vlo = sj, si, vi
        else:
            hi, lo, vlo = si, sj, vj
        if PRIORITY_ORDER[hi.priority] >= PRIORITY_ORDER[lo.priority]:
            return True  # the ⊥ slot is not of strictly higher priority: no restriction
        for r in vlo:
            if r in hi.units0 and self.overlap(r, hi.incident, lo.incident):
                return False
        return True

    def conflict_reason(self, i: int, vi: Value, j: int, vj: Value) -> str | None:
        """Human-readable name of the violated binary constraint (for logs/explanations)."""
        if self.compatible(i, vi, j, vj):
            return None
        return "no_overlap" if (vi and vj) else "priority_precedence"

    # ------------------------------------------------------------------ objective helpers
    def penalty(self, i: int, v: Value) -> int:
        return self.slots[i].weight if not v else 0

    def travel(self, i: int, v: Value) -> float:
        return self.slots[i].info[v].travel_min if v else 0.0

    def cost(self, i: int, v: Value) -> float:
        return self.slots[i].info[v].cost if v else 0.0

    def objective(self, assignment: dict[int, Value]) -> tuple[int, float]:
        unmet = sum(self.penalty(i, v) for i, v in assignment.items())
        travel = sum(self.travel(i, v) for i, v in assignment.items())
        return unmet, round(travel, 6)
