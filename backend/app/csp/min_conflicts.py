"""Min-Conflicts local search for the weighted partial CSP.

* State: a complete assignment (every slot holds a resource value or ⊥).
* Hard score: number of violated binary constraints, plus 1 if the budget is exceeded.
* Initial assignment (each restart): slots are visited in priority order with random
  tie-breaking inside a priority class. Each takes the value with the fewest conflicts against
  the slots already placed (ties → lower penalty → shorter travel → random).
* Repair step (hard score > 0): pick a conflicted slot uniformly at random and give it the
  value minimising (#conflicts, unmet penalty, travel). Ties are broken randomly.
* Improvement step (hard score = 0): the assignment is feasible and is recorded if it beats
  the incumbent on (unmet weight, travel). Then one ⊥ slot from the highest priority class
  that still has resource values is forced onto its least-conflicting resource value, which
  may create conflicts for the repair steps to fix. When no such slot exists, one random
  assigned slot moves to a conflict-free value with shorter travel, if there is one.
* Restarts: after ``patience`` steps without improving this restart's best (hard score,
  objective), up to ``max_restarts`` times, within a global ``max_iterations`` budget.
* Acceptance: only assignments with zero hard violations become the incumbent. If no feasible
  state was ever reached, a documented *projection repair* turns the lowest-priority
  conflicted resource holders into ⊥ until the hard score is 0. This always terminates
  because the all-⊥ assignment is feasible. ``repaired_slots`` reports how many slots changed.
"""

from __future__ import annotations

import random
from collections import defaultdict

from app.csp.model import CSPProblem, Value
from app.csp.search_common import Clock, Incumbent, SearchLimits, SolverResult


def min_conflicts(p: CSPProblem, domains: list[list[Value]], limits: SearchLimits) -> SolverResult:
    rng = random.Random(limits.seed)
    clock = Clock(limits.time_limit_s)
    checks0 = p.checks
    n = p.n
    D = [list(d) for d in domains]
    has_real = [any(d) for d in D]
    assign: list[Value | None] = [None] * n
    holders: dict[str, set[int]] = defaultdict(set)
    bottoms: dict[str, set[int]] = defaultdict(set)
    conf_count = [0] * n
    conflicted: set[int] = set()
    state = {"hard_pairs": 0, "spent": 0.0, "unmet": 0, "travel": 0.0}
    best = Incumbent()
    history: list[dict] = []
    st = {"iterations": 0, "restarts": 0, "repair_steps": 0, "improve_steps": 0,
          "best_conflict_score": None, "feasible_restarts": 0, "runs": 0,
          "first_feasible_ms": None, "repaired_slots": 0}

    def conflicts_of(i: int, v: Value) -> list[int]:
        cand: set[int] = set()
        if v:
            for r in v:
                cand |= holders.get(r, set())
                cand |= bottoms.get(r, set())
        else:
            for r in p.slots[i].units0:
                cand |= holders.get(r, set())
        cand.discard(i)
        return [j for j in cand if assign[j] is not None
                and not p.compatible(i, v, j, assign[j])]  # type: ignore[arg-type]

    def budget_bad(extra: float = 0.0) -> int:
        return int(p.budget is not None and state["spent"] + extra > p.budget + 1e-9)

    def hard() -> int:
        return state["hard_pairs"] + budget_bad()

    def bump(j: int, delta: int) -> None:
        conf_count[j] += delta
        if conf_count[j] > 0:
            conflicted.add(j)
        else:
            conflicted.discard(j)

    def set_value(i: int, v: Value) -> None:
        old = assign[i]
        if old is not None:
            for j in conflicts_of(i, old):
                bump(j, -1)
                bump(i, -1)
                state["hard_pairs"] -= 1
            if old:
                for r in old:
                    holders[r].discard(i)
            else:
                for r in p.slots[i].units0:
                    bottoms[r].discard(i)
            state["spent"] -= p.cost(i, old)
            state["unmet"] -= p.penalty(i, old)
            state["travel"] -= p.travel(i, old)
        assign[i] = v
        for j in conflicts_of(i, v):
            bump(j, 1)
            bump(i, 1)
            state["hard_pairs"] += 1
        if v:
            for r in v:
                holders[r].add(i)
        else:
            for r in p.slots[i].units0:
                bottoms[r].add(i)
        state["spent"] += p.cost(i, v)
        state["unmet"] += p.penalty(i, v)
        state["travel"] += p.travel(i, v)

    def score(i: int, v: Value) -> tuple:
        cur = assign[i]
        delta_cost = p.cost(i, v) - (p.cost(i, cur) if cur is not None else 0.0)
        return (len(conflicts_of(i, v)) + budget_bad(delta_cost), p.penalty(i, v),
                round(p.travel(i, v), 6), rng.random())

    def best_value(i: int, real_only: bool = False) -> Value:
        options = [v for v in D[i] if v] if real_only else D[i]
        return min(options, key=lambda v: score(i, v))

    def reset() -> None:
        for i in range(n):
            assign[i] = None
            conf_count[i] = 0
        holders.clear()
        bottoms.clear()
        conflicted.clear()
        state.update({"hard_pairs": 0, "spent": 0.0, "unmet": 0, "travel": 0.0})

    def record_if_better() -> None:
        if best.better(state["unmet"], state["travel"]):
            best.unmet, best.travel = state["unmet"], state["travel"]
            best.assignment = {i: assign[i] for i in range(n)}  # type: ignore[misc]
            best.found_at_ms = clock.ms()
            history.append({"t_ms": round(best.found_at_ms, 2), "unmet": best.unmet,
                            "travel": round(best.travel, 2), "iteration": st["iterations"]})
            if st["first_feasible_ms"] is None:
                st["first_feasible_ms"] = round(best.found_at_ms, 2)

    patience = max(300, limits.max_iterations // (2 * (limits.max_restarts + 1)))
    best_hard_overall: int | None = None

    for restart in range(limits.max_restarts + 1):
        if st["iterations"] >= limits.max_iterations or clock.expired():
            break
        if restart > 0:
            st["restarts"] += 1
        st["runs"] += 1
        reset()
        init_order = sorted(range(n), key=lambda i: (p.slots[i].weight * -1, rng.random()))
        for i in init_order:
            set_value(i, best_value(i))
        feasible_here = False
        run_best: tuple | None = None
        stagnation = 0
        while st["iterations"] < limits.max_iterations and not clock.expired():
            st["iterations"] += 1
            h = hard()
            best_hard_overall = h if best_hard_overall is None else min(best_hard_overall, h)
            key = (h, state["unmet"], round(state["travel"], 6))
            if run_best is None or key < run_best:
                run_best, stagnation = key, 0
            else:
                stagnation += 1
            if stagnation >= patience:
                break
            if h == 0:
                feasible_here = True
                record_if_better()
                st["improve_steps"] += 1
                bottom_cands = [i for i in range(n) if assign[i] == () and has_real[i]]
                if bottom_cands:
                    top_w = max(p.slots[i].weight for i in bottom_cands)
                    pool = [i for i in bottom_cands if p.slots[i].weight == top_w]
                    i = rng.choice(pool)
                    set_value(i, best_value(i, real_only=True))
                else:
                    i = rng.randrange(n) if n else 0
                    if n and assign[i]:
                        cur_t = p.travel(i, assign[i])  # type: ignore[arg-type]
                        better = [v for v in D[i] if v and p.travel(i, v) < cur_t
                                  and not conflicts_of(i, v)]
                        if better:
                            set_value(i, min(better, key=lambda v: p.travel(i, v)))
                continue
            st["repair_steps"] += 1
            if conflicted:
                i = rng.choice(sorted(conflicted))
            else:  # only the budget is violated: move a resource holder
                i = rng.choice([k for k in range(n) if assign[k]])
            set_value(i, best_value(i))
        if hard() == 0:
            feasible_here = True
            record_if_better()
        if feasible_here:
            st["feasible_restarts"] += 1

    if best.assignment is None and n > 0:
        # Projection repair of the final state (documented above).
        changed = 0
        while hard() > 0:
            holders_conf = [i for i in conflicted if assign[i]]
            if not holders_conf and budget_bad():
                holders_conf = [i for i in range(n) if assign[i]]
            i = max(holders_conf, key=lambda k: p.slots[k].rank)
            set_value(i, ())
            changed += 1
        st["repaired_slots"] = changed
        record_if_better()
    elif n == 0:
        best.unmet, best.travel, best.assignment = 0, 0.0, {}

    st.update({
        "best_conflict_score": best_hard_overall if best_hard_overall is not None else 0,
        "feasibility_rate": round(st["feasible_restarts"] / st["runs"], 4) if st["runs"] else 0.0,
        "constraint_checks": p.checks - checks0,
        "time_ms": round(clock.ms(), 3),
        "first_solution_ms": st["first_feasible_ms"],
        "proved_optimal": False,
        "limit_reached": st["iterations"] >= limits.max_iterations or clock.expired(),
        "best_unmet_weight": best.unmet if best.assignment is not None else None,
        "best_travel": round(best.travel, 3) if best.assignment is not None else None,
        "nodes": st["iterations"],
        "seed": limits.seed,
        "patience": patience,
        "variant": "Min-Conflicts (random conflicted var, min-conflict value) + restarts "
                   "+ objective perturbation",
    })
    return SolverResult("min_conflicts", best.assignment, st, history)
