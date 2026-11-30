"""Backtracking, CBJ and Min-Conflicts on hand-verifiable and random problems."""

import random

import pytest

from app.csp.ac3 import ac3
from app.csp.cbj import cbj
from app.csp.engine import ALGORITHMS, run_solver
from app.csp.search_common import SearchLimits
from app.csp.validator import validate

from tests.helpers import build, incident, manual_problem, req, unit

LIM = SearchLimits(time_limit_s=10, node_limit=500_000, max_iterations=5000, max_restarts=3, seed=7)


def _random_case(seed: int, n_inc: int = 7, n_units: int = 5):
    rng = random.Random(seed)
    pris = ["super_emergency", "emergency", "less_urgent"]
    units = [unit(f"A{k}", base=f"B{k}", caps=("BLS", "ALS") if k % 2 else ("BLS",))
             for k in range(n_units)]
    incs, minutes = [], {}
    for i in range(n_inc):
        slots = [req(caps=("ALS",) if rng.random() < 0.3 else ()) for _ in range(rng.randint(1, 2))]
        pr = rng.choice(pris)
        incs.append(incident(f"I{i}", slots, priority=pr, t=rng.choice([0, 20, 200]), node=i,
                             window={"super_emergency": 30, "emergency": 60, "less_urgent": 120}[pr]))
        for k in range(n_units):
            minutes[(f"B{k}", i)] = rng.randint(3, 45)
    return build(incs, units, minutes)


@pytest.mark.parametrize("seed", range(6))
def test_all_algorithms_feasible_and_complete_search_agrees(seed):
    p, tr, bk = _random_case(seed)
    doms = ac3(p).domains
    results = {a: run_solver(p, a, doms, LIM) for a in ALGORITHMS}
    for a, res in results.items():
        assert res.assignment is not None, a
        assert validate(p, res.assignment, tr, bk) == [], a
    bt, cb = results["backtracking"], results["cbj"]
    assert bt.stats["proved_optimal"] and cb.stats["proved_optimal"]
    assert p.objective(bt.assignment) == p.objective(cb.assignment)
    mc_obj = p.objective(results["min_conflicts"].assignment)
    assert mc_obj[0] >= p.objective(bt.assignment)[0]  # local search never beats the optimum


def test_ac3_preserves_optimum():
    for seed in range(4):
        p, *_ = _random_case(seed)
        raw = run_solver(p, "backtracking", p.initial_domains(), LIM)
        red = run_solver(p, "backtracking", ac3(p).domains, LIM)
        assert p.objective(raw.assignment) == p.objective(red.assignment)


def test_super_emergency_served_before_less_urgent():
    p, tr, bk = build([incident("L", [req()], priority="less_urgent", window=120, node=2),
                       incident("S", [req()], priority="super_emergency", window=30)],
                      [unit("A1")], {("B1", 1): 5, ("B1", 2): 5})
    for a in ALGORITHMS:
        res = run_solver(p, a, ac3(p).domains, LIM)
        served = {p.slots[i].incident for i, v in res.assignment.items() if v}
        assert served == {"S"}, a


def test_cbj_backjumps_over_irrelevant_variables():
    # Order X0..X4. X0 ∈ {a, b} tries a first (shorter travel). X1..X3 are irrelevant (own
    # units). X4's values all contain unit a, so with X0=a X4 has no value: its conflict set
    # is {X0}, CBJ must jump from depth 4 straight to depth 0, skipping X1..X3.
    doms = [[("a",), ("b",)], [("c1",), ("c2",)], [("d1",), ("d2",)], [("e1",), ("e2",)],
            [("a", "x"), ("a", "y")]]
    p = manual_problem(doms, strict=True, travel={"a": 1, "b": 2, "x": 1, "y": 2})
    p.degree = [1, 1, 1, 1, 1]  # neutralise degree so static order = rank order
    res = cbj(p, p.initial_domains(), LIM, value_order="travel")
    assert res.assignment is not None and res.assignment[0] == ("b",)
    assert res.stats["backjumps"] >= 1
    assert res.stats["max_jump_distance"] == 4
    assert res.stats["vars_skipped_by_jumps"] >= 3


def test_min_conflicts_reproducible_with_seed_and_zero_violations():
    p, tr, bk = _random_case(11, n_inc=12, n_units=5)
    doms = ac3(p).domains
    a = run_solver(p, "min_conflicts", doms, LIM)
    b = run_solver(p, "min_conflicts", doms, LIM)
    assert a.assignment == b.assignment
    assert validate(p, a.assignment, tr, bk) == []


def test_strict_mode_infeasible_detected_by_search():
    # 3 slots, 2 units, pairwise all-different, AC-3 cannot see the pigeonhole
    p = manual_problem([[("a",), ("b",)]] * 3, strict=True)
    r = ac3(p)
    assert r.consistent
    for a in ("backtracking", "cbj"):
        res = run_solver(p, a, r.domains, LIM)
        assert res.assignment is None and res.stats["limit_reached"] is False
