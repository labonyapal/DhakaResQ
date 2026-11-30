"""Chronological backtracking search with forward checking (FC) and branch-and-bound.

Exact variant implemented
-------------------------
* Depth-first, chronological backtracking.
* Variable ordering: priority tier first (super-emergency slots before emergency before
  less-urgent), then dynamic MRV within the tier (fewest remaining *resource* values in the
  current, forward-checked domain); ties → degree heuristic (most constraint neighbours);
  ties → rank. Tiering means the cross-class precedence constraint only ever restricts
  *future* lower-priority slots, so it never causes dead ends on its own.
* Value ordering: LCV (``search_common.order_values``); ⊥ last.
* Forward checking after each assignment: for every unassigned slot that shares a unit with
  the new value (or, for ⊥, could use one of its units), remove values that violate a binary
  constraint with it. An emptied domain (no value at all, not even ⊥) causes an immediate
  retreat (FC wipeout).
* Branch-and-bound for the weighted partial CSP: lower bound = unmet weight so far + weight of
  every unassigned slot whose current domain has no resource value left; travel so far is a
  lower bound on final travel. Subtrees that cannot beat the incumbent are pruned.
* Global budget (if set): partial cost must stay ≤ budget.
The search is complete: if it finishes before the limits, the incumbent is optimal for the
(AC-3-reduced, solution-preserving) domains.
"""

from __future__ import annotations

import sys

from app.csp.model import PRIORITY_ORDER, CSPProblem, Value
from app.csp.search_common import (
    Clock, Incumbent, SearchLimits, SolverResult, order_values, unit_demand,
)

_STOP = object()


def backtracking(p: CSPProblem, domains: list[list[Value]], limits: SearchLimits,
                 value_order: str = "lcv") -> SolverResult:
    sys.setrecursionlimit(max(sys.getrecursionlimit(), p.n * 4 + 1000))
    clock = Clock(limits.time_limit_s)
    checks0 = p.checks
    D = [list(d) for d in domains]
    real_size = [sum(1 for v in d if v) for d in D]
    assign: list[Value | None] = [None] * p.n
    unassigned = set(range(p.n))
    demand = unit_demand(p)
    weight = [s.weight for s in p.slots]
    rank = [s.rank for s in p.slots]
    tier = [PRIORITY_ORDER[s.priority] for s in p.slots]
    deg = p.degree
    best = Incumbent()
    st = {"nodes": 0, "backtracks": 0, "fc_wipeouts": 0, "bound_prunes": 0,
          "budget_prunes": 0, "solutions": 0, "max_depth": 0}
    history: list[dict] = []
    timed_out = [False]

    def forward_check(var: int, v: Value) -> list[tuple[int, list[Value]]] | None:
        units = v if v else p.slots[var].units0
        cand: set[int] = set()
        for r in units:
            cand.update(p.unit_vars.get(r, ()))
        cand &= unassigned
        cand.discard(var)
        nb = p.neighbors[var]
        trail: list[tuple[int, list[Value]]] = []
        for j in cand:
            if j not in nb:
                continue
            old = D[j]
            new = [w for w in old if p.compatible(var, v, j, w)]
            if len(new) != len(old):
                trail.append((j, old))
                D[j] = new
                real_size[j] = sum(1 for w in new if w)
                if not new:
                    undo(trail)
                    return None
        return trail

    def undo(trail: list[tuple[int, list[Value]]]) -> None:
        for j, old in reversed(trail):
            D[j] = old
            real_size[j] = sum(1 for w in old if w)

    def recurse(unmet: int, travel: float, spent: float, depth: int):
        if clock.expired() or st["nodes"] >= limits.node_limit:
            timed_out[0] = True
            return _STOP
        st["max_depth"] = max(st["max_depth"], depth)
        if not unassigned:
            st["solutions"] += 1
            if best.better(unmet, travel):
                best.unmet, best.travel = unmet, travel
                best.assignment = {i: assign[i] for i in range(p.n)}  # type: ignore[misc]
                best.found_at_ms = clock.ms()
                history.append({"t_ms": round(best.found_at_ms, 2), "unmet": unmet,
                                "travel": round(travel, 2), "nodes": st["nodes"]})
            return None
        lb = unmet
        var, key = -1, None
        for j in unassigned:
            rs = real_size[j]
            if rs == 0:
                lb += weight[j]
            k = (tier[j], rs, -deg[j], rank[j])
            if key is None or k < key:
                var, key = j, k
        if not best.can_improve(lb, travel):
            st["bound_prunes"] += 1
            return None
        # lower bound contributed by *other* unassigned slots that can only take ⊥
        others_lb = lb - unmet - (weight[var] if real_size[var] == 0 else 0)
        for v in order_values(p, var, D[var], demand, value_order):
            st["nodes"] += 1
            if p.budget is not None and v and spent + p.cost(var, v) > p.budget:
                st["budget_prunes"] += 1
                continue
            nu = unmet + (weight[var] if not v else 0)
            nt = travel + p.travel(var, v)
            if not best.can_improve(nu + others_lb, nt):
                st["bound_prunes"] += 1
                continue
            trail = forward_check(var, v)
            if trail is None:
                st["fc_wipeouts"] += 1
                continue
            assign[var] = v
            unassigned.discard(var)
            r = recurse(nu, nt, spent + p.cost(var, v), depth + 1)
            unassigned.add(var)
            assign[var] = None
            undo(trail)
            if r is _STOP:
                return _STOP
        st["backtracks"] += 1
        return None

    recurse(0, 0.0, 0.0, 0)
    st.update({
        "constraint_checks": p.checks - checks0,
        "time_ms": round(clock.ms(), 3),
        "first_solution_ms": history[0]["t_ms"] if history else None,
        "proved_optimal": (not timed_out[0]) and best.assignment is not None,
        "limit_reached": timed_out[0],
        "best_unmet_weight": best.unmet if best.assignment else None,
        "best_travel": round(best.travel, 3) if best.assignment else None,
        "variant": f"chronological BT + forward checking + tiered MRV/degree + {value_order.upper()} + B&B",
    })
    return SolverResult("backtracking", best.assignment, st, history)
