"""Pure pipeline: AC-3 → solver → independent validation → analysis.

Every algorithm receives the *same* problem object and the same AC-3-reduced domains, so the
comparison is fair (§8 "Fair comparison requirement").
"""

from __future__ import annotations

import time

from app.csp.ac3 import AC3Result, ac3
from app.csp.analysis import analyse
from app.csp.backtracking import backtracking
from app.csp.builder import BackFn, TravelFn
from app.csp.cbj import cbj
from app.csp.min_conflicts import min_conflicts
from app.csp.model import CSPProblem
from app.csp.search_common import SearchLimits, SolverResult
from app.csp.validator import validate

ALGORITHMS = ("backtracking", "cbj", "min_conflicts")


def run_solver(p: CSPProblem, algorithm: str, domains, limits: SearchLimits) -> SolverResult:
    if algorithm == "backtracking":
        return backtracking(p, domains, limits)
    if algorithm == "cbj":
        return cbj(p, domains, limits)
    if algorithm == "min_conflicts":
        return min_conflicts(p, domains, limits)
    raise ValueError(f"unknown algorithm {algorithm!r}")


def run_pipeline(p: CSPProblem, algorithm: str, limits: SearchLimits, travel: TravelFn,
                 back: BackFn, units_available: int, ac3_result: AC3Result | None = None) -> dict:
    t0 = time.perf_counter()
    if ac3_result is None:
        ac3_result = ac3(p)
    if not ac3_result.consistent:
        solver = SolverResult(algorithm, None, {"skipped": "AC-3 detected total wipeout"})
    else:
        solver = run_solver(p, algorithm, ac3_result.domains, limits)
    violations = (validate(p, solver.assignment, travel, back)
                  if solver.assignment is not None else [])
    analysis = analyse(p, solver.assignment, ac3_result, units_available)
    feasible = solver.assignment is not None and not violations
    return {
        "algorithm": algorithm,
        "feasible": feasible,
        "violations": violations,
        "solver_stats": solver.stats,
        "history": solver.history,
        "ac3": ac3_result,
        "analysis": analysis,
        "pipeline_ms": round((time.perf_counter() - t0) * 1000, 3),
    }
