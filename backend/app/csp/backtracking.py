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

Where each technique appears in the code (search for the tag):
  [MRV]     Minimum Remaining Values      – variable selection in recurse()
  [DEGREE]  Degree heuristic (tie-break)  – variable selection in recurse()
  [LCV]     Least Constraining Value      – value ordering in recurse()
  [FC]      Forward Checking              – forward_check(), undo(), call site in recurse()
  [B&B]     Branch and Bound              – lower bound + incumbent pruning in recurse()
  [BUDGET]  Budget pruning                – cost check before assigning in recurse()
"""

from __future__ import annotations

import sys

from app.csp.model import PRIORITY_ORDER, CSPProblem, Value
from app.csp.search_common import (
    Clock, Incumbent, SearchLimits, SolverResult, order_values, unit_demand,
)

# Sentinel returned up the recursion when the time/node limit is hit, so the whole search stops.
_STOP = object()


def backtracking(p: CSPProblem, domains: list[list[Value]], limits: SearchLimits,
                 value_order: str = "lcv") -> SolverResult:
    sys.setrecursionlimit(max(sys.getrecursionlimit(), p.n * 4 + 1000))
    clock = Clock(limits.time_limit_s)
    checks0 = p.checks

    # Working copy of the domains. [FC] prunes these in place and undo() restores them.
    D = [list(d) for d in domains]

    # [MRV] real_size[j] = number of *real resource* values (not ⊥/None) left in slot j's domain.
    # This is the "remaining values" count MRV uses; it is kept up to date by [FC].
    # [B&B] A slot with real_size == 0 can only take ⊥, so its weight is guaranteed unmet
    # and is added to the lower bound.
    real_size = [sum(1 for v in d if v) for d in D]

    assign: list[Value | None] = [None] * p.n
    unassigned = set(range(p.n))

    # [LCV] How many slots compete for each unit; used by order_values() to rank values
    # by how little they constrain other slots.
    demand = unit_demand(p)

    # [B&B] Weight of each slot = penalty if it is left unserved (⊥). Used for the bound.
    weight = [s.weight for s in p.slots]
    rank = [s.rank for s in p.slots]

    # Priority tier: super-emergency < emergency < less-urgent (lower = picked first).
    tier = [PRIORITY_ORDER[s.priority] for s in p.slots]

    # [DEGREE] deg[j] = number of constraint neighbours of slot j (used as MRV tie-breaker).
    deg = p.degree

    # [B&B] Incumbent = best complete solution found so far (the "bound" to beat).
    best = Incumbent()

    st = {"nodes": 0, "backtracks": 0, "fc_wipeouts": 0, "bound_prunes": 0,
          "budget_prunes": 0, "solutions": 0, "max_depth": 0}
    history: list[dict] = []
    timed_out = [False]

    # ------------------------------------------------------------------------------------
    # [FC] FORWARD CHECKING
    # After assigning value v to slot `var`, look ahead at every *unassigned* neighbour that
    # could clash with it, and delete from its domain every value that is no longer
    # compatible. If some neighbour's domain becomes empty, this assignment is a dead end
    # (FC wipeout) and we return None so the caller skips it immediately.
    # Returns a "trail" of (slot, old_domain) so the pruning can be undone on backtrack.
    # ------------------------------------------------------------------------------------
    def forward_check(var: int, v: Value) -> list[tuple[int, list[Value]]] | None:
        # [FC] Units involved: the chosen units, or (if v is ⊥) all units var could have used.
        units = v if v else p.slots[var].units0
        # [FC] Candidate slots to check = unassigned slots that use any of those units.
        cand: set[int] = set()
        for r in units:
            cand.update(p.unit_vars.get(r, ()))
        cand &= unassigned
        cand.discard(var)
        nb = p.neighbors[var]
        trail: list[tuple[int, list[Value]]] = []
        for j in cand:
            if j not in nb:          # [FC] only constraint neighbours can be affected
                continue
            old = D[j]
            # [FC] Keep only values of j that are consistent with var = v.
            new = [w for w in old if p.compatible(var, v, j, w)]
            if len(new) != len(old):
                trail.append((j, old))           # [FC] remember old domain for undo
                D[j] = new
                real_size[j] = sum(1 for w in new if w)   # [MRV] refresh remaining-values count
                if not new:
                    # [FC] Domain wipeout → this value cannot lead to a solution.
                    undo(trail)
                    return None
        return trail

    # [FC] Restore the domains pruned by forward_check() (called when backtracking).
    def undo(trail: list[tuple[int, list[Value]]]) -> None:
        for j, old in reversed(trail):
            D[j] = old
            real_size[j] = sum(1 for w in old if w)   # [MRV] restore remaining-values count

    # ------------------------------------------------------------------------------------
    # Recursive chronological backtracking.
    #   unmet  = total weight of slots assigned ⊥ so far       ([B&B] cost part 1)
    #   travel = total travel distance/time so far             ([B&B] cost part 2)
    #   spent  = total resource cost used so far               ([BUDGET])
    # ------------------------------------------------------------------------------------
    def recurse(unmet: int, travel: float, spent: float, depth: int):
        if clock.expired() or st["nodes"] >= limits.node_limit:
            timed_out[0] = True
            return _STOP
        st["max_depth"] = max(st["max_depth"], depth)

        # Complete assignment reached.
        if not unassigned:
            st["solutions"] += 1
            # [B&B] If this solution beats the incumbent, it becomes the new bound.
            if best.better(unmet, travel):
                best.unmet, best.travel = unmet, travel
                best.assignment = {i: assign[i] for i in range(p.n)}  # type: ignore[misc]
                best.found_at_ms = clock.ms()
                history.append({"t_ms": round(best.found_at_ms, 2), "unmet": unmet,
                                "travel": round(travel, 2), "nodes": st["nodes"]})
            return None

        # [B&B] Start the lower bound with the unmet weight already committed.
        lb = unmet
        var, key = -1, None
        for j in unassigned:
            rs = real_size[j]
            if rs == 0:
                # [B&B] No real value left for j → it must be ⊥ → its weight is surely unmet.
                lb += weight[j]
            # VARIABLE SELECTION key (smallest wins), compared left to right:
            #   tier[j]   – higher-priority emergencies first
            #   rs        – [MRV] fewest remaining real values first
            #   -deg[j]   – [DEGREE] tie-break: most constraint neighbours first
            #   rank[j]   – final deterministic tie-break
            k = (tier[j], rs, -deg[j], rank[j])
            if key is None or k < key:
                var, key = j, k

        # [B&B] PRUNE: even the optimistic lower bound cannot beat the incumbent → cut subtree.
        if not best.can_improve(lb, travel):
            st["bound_prunes"] += 1
            return None

        # [B&B] lower bound contributed by *other* unassigned slots that can only take ⊥
        others_lb = lb - unmet - (weight[var] if real_size[var] == 0 else 0)

        # [LCV] VALUE ORDERING: order_values() tries the least constraining value first
        # (the one that rules out the fewest options for other slots); ⊥ is tried last.
        for v in order_values(p, var, D[var], demand, value_order):
            st["nodes"] += 1

            # [BUDGET] PRUNING: skip a value if using it would push total cost over the budget.
            if p.budget is not None and v and spent + p.cost(var, v) > p.budget:
                st["budget_prunes"] += 1
                continue

            # [B&B] Cost after choosing v: add weight if v is ⊥, add travel for v.
            nu = unmet + (weight[var] if not v else 0)
            nt = travel + p.travel(var, v)
            # [B&B] PRUNE this value if (new cost + bound of others) cannot beat the incumbent.
            if not best.can_improve(nu + others_lb, nt):
                st["bound_prunes"] += 1
                continue

            # [FC] Look ahead; None means some future domain was wiped out → skip value.
            trail = forward_check(var, v)
            if trail is None:
                st["fc_wipeouts"] += 1
                continue

            # Assign and go deeper.
            assign[var] = v
            unassigned.discard(var)
            r = recurse(nu, nt, spent + p.cost(var, v), depth + 1)   # [BUDGET] carry cost spent

            # Backtrack: un-assign and [FC] restore pruned domains.
            unassigned.add(var)
            assign[var] = None
            undo(trail)
            if r is _STOP:
                return _STOP

        # All values of `var` tried → chronological backtrack to the previous variable.
        st["backtracks"] += 1
        return None

    recurse(0, 0.0, 0.0, 0)
    st.update({
        "constraint_checks": p.checks - checks0,
        "time_ms": round(clock.ms(), 3),
        "first_solution_ms": history[0]["t_ms"] if history else None,
        # [B&B] Search finished without hitting limits → incumbent is proven optimal.
        "proved_optimal": (not timed_out[0]) and best.assignment is not None,
        "limit_reached": timed_out[0],
        "best_unmet_weight": best.unmet if best.assignment else None,
        "best_travel": round(best.travel, 3) if best.assignment else None,
        "variant": f"chronological BT + forward checking + tiered MRV/degree + {value_order.upper()} + B&B",
    })
    return SolverResult("backtracking", best.assignment, st, history)
