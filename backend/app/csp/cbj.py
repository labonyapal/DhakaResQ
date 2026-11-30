"""Conflict-Directed Backjumping (Prosser 1993) with branch-and-bound.

Variant
-------
* Static variable order computed once from the AC-3-reduced domains: priority tier, then
  fewest resource values (MRV), then highest degree, then rank (same keys as Backtracking). Value order: LCV, ⊥ last (same as Backtracking).
* Backward checking: a candidate value at depth d is tested against past assignments only.
  The past variables that can conflict are found through unit indexes, and they are tested in
  increasing depth order. The *earliest* conflicting depth is added to conf(d).
* Conflict sets: conf(d) collects, for every rejected value of the variable at depth d, the
  past depth(s) responsible:
      binary conflict                       → {earliest conflicting depth}
      ⊥ exceeds incumbent's unmet weight    → {depths currently assigned ⊥}
      tie on unmet, travel bound            → {all past depths}
      budget exceeded                       → {depths holding resource values}
* Dead end at depth d: jump to h = max(conf(d)), merge conf(h) ← conf(h) ∪ conf(d) − {h}, and
  unassign every depth in (h, d]. If conf(d) = ∅, no past choice can help, so the search space
  is exhausted (the incumbent is optimal).
* After each solution the bound is tightened. The leaf is rejected with conf ⊇ all past depths
  because travel depends on every assignment.
Nogoods learned under a looser bound stay valid under a tighter one, so this stays sound.
"""

from __future__ import annotations

from collections import defaultdict

from app.csp.model import PRIORITY_ORDER, CSPProblem, Value
from app.csp.search_common import (
    Clock, Incumbent, SearchLimits, SolverResult, order_values, unit_demand,
)


def cbj(p: CSPProblem, domains: list[list[Value]], limits: SearchLimits,
        value_order: str = "lcv") -> SolverResult:
    clock = Clock(limits.time_limit_s)
    checks0 = p.checks
    n = p.n
    real0 = [sum(1 for v in d if v) for d in domains]
    order = sorted(range(n), key=lambda i: (PRIORITY_ORDER[p.slots[i].priority], real0[i],
                                            -p.degree[i], p.slots[i].rank))
    demand = unit_demand(p)
    vals = [order_values(p, order[d], domains[order[d]], demand, value_order) for d in range(n)]
    ptr = [0] * n
    conf: list[set[int]] = [set() for _ in range(n)]
    value_at: list[Value | None] = [None] * n
    unit_holders: dict[str, list[int]] = defaultdict(list)
    bottom_holders: dict[str, list[int]] = defaultdict(list)
    bottom_depths: set[int] = set()
    real_depths: set[int] = set()
    acc = {"unmet": 0, "travel": 0.0, "spent": 0.0}
    best = Incumbent()
    history: list[dict] = []
    st = {"nodes": 0, "backtracks": 0, "backjumps": 0, "vars_skipped_by_jumps": 0,
          "max_jump_distance": 0, "bound_prunes": 0, "budget_prunes": 0, "solutions": 0,
          "max_depth": 0}

    def place(d: int, v: Value) -> None:
        var = order[d]
        value_at[d] = v
        if v:
            for r in v:
                unit_holders[r].append(d)
            real_depths.add(d)
        else:
            for r in p.slots[var].units0:
                bottom_holders[r].append(d)
            bottom_depths.add(d)
        acc["unmet"] += p.penalty(var, v)
        acc["travel"] += p.travel(var, v)
        acc["spent"] += p.cost(var, v)

    def unplace(d: int) -> None:
        v = value_at[d]
        if v is None:
            return
        var = order[d]
        if v:
            for r in v:
                unit_holders[r].remove(d)
            real_depths.discard(d)
        else:
            for r in p.slots[var].units0:
                bottom_holders[r].remove(d)
            bottom_depths.discard(d)
        acc["unmet"] -= p.penalty(var, v)
        acc["travel"] -= p.travel(var, v)
        acc["spent"] -= p.cost(var, v)
        value_at[d] = None

    def check(d: int, v: Value) -> set[int] | None:
        var = order[d]
        cand: set[int] = set()
        if v:
            for r in v:
                cand.update(unit_holders.get(r, ()))
                cand.update(bottom_holders.get(r, ()))
        else:
            for r in p.slots[var].units0:
                cand.update(unit_holders.get(r, ()))
        for q in sorted(cand):
            if not p.compatible(var, v, order[q], value_at[q]):  # type: ignore[arg-type]
                return {q}
        nu = acc["unmet"] + p.penalty(var, v)
        nt = acc["travel"] + p.travel(var, v)
        if not best.can_improve(nu, nt):
            st["bound_prunes"] += 1
            if nu > best.unmet:
                return set(bottom_depths)
            return set(range(d))
        if p.budget is not None and v and acc["spent"] + p.cost(var, v) > p.budget:
            st["budget_prunes"] += 1
            return set(real_depths)
        return None

    exhausted = n == 0
    timed_out = False
    if n == 0:
        best.unmet, best.travel, best.assignment = 0, 0.0, {}
    d = 0
    while n > 0:
        if clock.expired() or st["nodes"] >= limits.node_limit:
            timed_out = True
            break
        placed = False
        while ptr[d] < len(vals[d]):
            v = vals[d][ptr[d]]
            ptr[d] += 1
            st["nodes"] += 1
            culprits = check(d, v)
            if culprits is None:
                place(d, v)
                placed = True
                break
            conf[d] |= culprits
        if placed:
            st["max_depth"] = max(st["max_depth"], d + 1)
            if d == n - 1:
                st["solutions"] += 1
                if best.better(acc["unmet"], acc["travel"]):
                    best.unmet, best.travel = acc["unmet"], acc["travel"]
                    best.assignment = {order[k]: value_at[k] for k in range(n)}  # type: ignore[misc]
                    best.found_at_ms = clock.ms()
                    history.append({"t_ms": round(best.found_at_ms, 2), "unmet": best.unmet,
                                    "travel": round(best.travel, 2), "nodes": st["nodes"]})
                unplace(d)
                conf[d] |= set(range(d))
                continue
            d += 1
            ptr[d] = 0
            conf[d] = set()
            continue
        # ---- dead end at depth d -------------------------------------------------------
        if not conf[d]:
            exhausted = True
            break
        h = max(conf[d])
        st["backtracks"] += 1
        if h < d - 1:
            st["backjumps"] += 1
            st["vars_skipped_by_jumps"] += d - 1 - h
        st["max_jump_distance"] = max(st["max_jump_distance"], d - h)
        conf[h] |= conf[d] - {h}
        conf[d] = set()
        ptr[d] = 0
        for k in range(d - 1, h, -1):
            unplace(k)
            conf[k] = set()
            ptr[k] = 0
        unplace(h)
        d = h

    st.update({
        "constraint_checks": p.checks - checks0,
        "time_ms": round(clock.ms(), 3),
        "first_solution_ms": history[0]["t_ms"] if history else None,
        "proved_optimal": exhausted and best.assignment is not None,
        "limit_reached": timed_out,
        "best_unmet_weight": best.unmet if best.assignment else None,
        "best_travel": round(best.travel, 3) if best.assignment else None,
        "variant": f"Prosser CBJ (backward checking) + static tiered MRV/degree + {value_order.upper()} + B&B",
    })
    return SolverResult("cbj", best.assignment, st, history)
