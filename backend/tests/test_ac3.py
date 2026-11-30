"""AC-3 propagation and wipeout detection on known CSP examples."""

from app.csp.ac3 import ac3

from tests.helpers import build, incident, manual_problem, req, unit


def test_strict_total_wipeout_detected():
    # two slots needing a distinct unit, only one unit exists → inconsistent
    p = manual_problem([[("a",)], [("a",)]], strict=True)
    r = ac3(p)
    assert not r.consistent
    assert r.wipeouts and r.wipeouts[0]["kind"] == "total"


def test_strict_chain_propagation():
    # A∈{a}, B∈{a,b}, C∈{b,c}  (all-different via no-overlap) → B={b}, C={c}
    p = manual_problem([[("a",)], [("a",), ("b",)], [("b",), ("c",)]], strict=True)
    r = ac3(p)
    assert r.consistent
    assert r.domains == [[("a",)], [("b",)], [("c",)]]
    assert r.values_removed == 2
    assert r.size_before == [1, 2, 2] and r.size_after == [1, 1, 1]


def test_partial_precedence_prunes_lower_priority():
    # high slot H can only use A1; lower slot L could use A1 or A2 → A1 pruned from L
    p, *_ = build([incident("H", [req()], priority="super_emergency", window=30),
                   incident("L", [req()], priority="less_urgent", node=2, window=120)],
                  [unit("A1"), unit("A2", base="B2")],
                  {("B1", 1): 5, ("B1", 2): 5, ("B2", 2): 9})
    lo = next(s.idx for s in p.slots if s.incident == "L")
    r = ac3(p)
    assert r.consistent
    assert ("A1",) not in r.domains[lo] and ("A2",) in r.domains[lo]


def test_partial_real_domain_wipeout_reported():
    p, *_ = build([incident("H", [req()], priority="super_emergency", window=30),
                   incident("L", [req()], priority="less_urgent", node=2, window=120)],
                  [unit("A1")], {("B1", 1): 5, ("B1", 2): 5})
    r = ac3(p)
    assert r.consistent  # ⊥ keeps the partial CSP consistent
    assert any(w["kind"] == "real" and w["incident"] == "L" for w in r.wipeouts)


def test_unary_wipeout_reported():
    p, *_ = build([incident("I1", [req(caps=("ALS",))])], [unit("A1")], {("B1", 1): 5})
    r = ac3(p)
    assert r.unary_wipeouts and r.unary_wipeouts[0]["eliminated"] == {"capability": 1}
