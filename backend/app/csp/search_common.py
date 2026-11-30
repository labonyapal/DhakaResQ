"""Types and helpers shared by the three solvers (identical limits/objective → fair comparison)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from app.csp.model import CSPProblem, Value


@dataclass
class SearchLimits:
    time_limit_s: float = 10.0
    node_limit: int = 200_000  # BT / CBJ: value assignments attempted
    max_iterations: int = 20_000  # Min-Conflicts: total repair steps (all restarts)
    max_restarts: int = 5  # Min-Conflicts
    seed: int = 42


@dataclass
class Incumbent:
    """Best complete assignment so far under the lexicographic objective (unmet, travel)."""
    unmet: float = float("inf")
    travel: float = float("inf")
    assignment: dict[int, Value] | None = None
    found_at_ms: float | None = None

    def better(self, unmet: float, travel: float) -> bool:
        return unmet < self.unmet or (unmet == self.unmet and travel < self.travel - 1e-9)

    def can_improve(self, unmet_lb: float, travel_lb: float) -> bool:
        """Bound test used for pruning: could any completion beat the incumbent?"""
        return unmet_lb < self.unmet or (unmet_lb == self.unmet and travel_lb < self.travel - 1e-9)


@dataclass
class SolverResult:
    algorithm: str
    assignment: dict[int, Value] | None
    stats: dict = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)  # incumbent improvements


class Clock:
    def __init__(self, limit_s: float) -> None:
        self.t0 = time.perf_counter()
        self.limit = limit_s

    def ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000

    def expired(self) -> bool:
        return time.perf_counter() - self.t0 > self.limit


def unit_demand(p: CSPProblem) -> dict[str, int]:
    """How many slots list each unit in their (unary-filtered) domain – static LCV proxy."""
    return {r: len(vs) for r, vs in p.unit_vars.items()}


def order_values(p: CSPProblem, var: int, dom: list[Value], demand: dict[str, int],
                 mode: str = "lcv") -> list[Value]:
    """Least-Constraining-Value ordering.

    A value that uses units demanded by few other slots rules out the fewest options of other
    variables (exact for the no-overlap constraint when intervals all overlap). Ties are
    broken by travel time. ⊥ is always tried last because it carries the unmet penalty.
    """
    real = [v for v in dom if v]
    if mode == "lcv":
        real.sort(key=lambda v: (sum(demand.get(r, 0) for r in v), p.travel(var, v)))
    else:  # "travel"
        real.sort(key=lambda v: p.travel(var, v))
    return real + [v for v in dom if not v]
