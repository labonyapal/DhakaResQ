"""Unit tests for every hard constraint (§14)."""

from app.csp.validator import validate

from tests.helpers import build, incident, req, unit


def _names(violations):
    return {v["constraint"] for v in violations}


def test_type_compatibility_rejected():
    p, tr, bk = build([incident("I1", [req("ambulance")])],
                      [unit("F1", rtype="fire", caps=("pump",)), unit("A1")],
                      {("B1", 1): 5})
    assert p.slots[0].domain0 == [("A1",)]
    assert "type" in _names(validate(p, {0: ("F1",)}, tr, bk))


def test_capability_rejected():
    p, tr, bk = build([incident("I1", [req("ambulance", caps=("ALS",))])],
                      [unit("A1", caps=("BLS",)), unit("A2", caps=("BLS", "ALS"))],
                      {("B1", 1): 5})
    assert p.slots[0].domain0 == [("A2",)]
    assert p.slots[0].eliminated["capability"] == 1
    assert "capability" in _names(validate(p, {0: ("A1",)}, tr, bk))


def test_ambulance_capacity():
    p, *_ = build([incident("I1", [req("ambulance", min_capacity=2)])],
                  [unit("A1", capacity=1), unit("A2", capacity=2)], {("B1", 1): 5})
    assert p.slots[0].domain0 == [("A2",)]


def test_unavailable_units_excluded():
    p, tr, bk = build([incident("I1", [req()])],
                      [unit("A1", state="unavailable"), unit("A2")], {("B1", 1): 5})
    assert p.slots[0].domain0 == [("A2",)]
    assert "availability" in _names(validate(p, {0: ("A1",)}, tr, bk))


def test_deadline_feasibility():
    units = [unit("A1", base="FAR"), unit("A2", base="NEAR")]
    minutes = {("FAR", 1): 40, ("NEAR", 1): 10}
    p, tr, bk = build([incident("I1", [req()], priority="super_emergency", window=30)], units, minutes)
    assert p.slots[0].domain0 == [("A2",)]
    assert p.slots[0].eliminated["deadline"] == 1
    assert "travel_time_deadline" in _names(validate(p, {0: ("A1",)}, tr, bk))
    p2, *_ = build([incident("I1", [req()], window=60)], units, minutes)
    assert len(p2.slots[0].domain0) == 2


def test_unreachable_route_rejected():
    p, tr, bk = build([incident("I1", [req()])], [unit("A1", base="CUT"), unit("A2")],
                      {("B1", 1): 5})  # no entry for CUT → no route
    assert p.slots[0].domain0 == [("A2",)]
    assert p.slots[0].eliminated["unreachable"] == 1
    assert "road_accessibility" in _names(validate(p, {0: ("A1",)}, tr, bk))


def test_no_overlap_double_booking_detected():
    p, tr, bk = build([incident("I1", [req()]), incident("I2", [req()], node=2)],
                      [unit("A1")], {("B1", 1): 5, ("B1", 2): 5})
    assert 1 in p.neighbors[0]
    assert not p.compatible(0, ("A1",), 1, ("A1",))
    assert "no_overlap" in _names(validate(p, {0: ("A1",), 1: ("A1",)}, tr, bk))


def test_same_unit_reusable_when_intervals_do_not_overlap():
    p, tr, bk = build([incident("I1", [req()], t=0), incident("I2", [req()], node=2, t=500)],
                      [unit("A1")], {("B1", 1): 5, ("B1", 2): 5})
    assert p.compatible(0, ("A1",), 1, ("A1",))
    assert validate(p, {0: ("A1",), 1: ("A1",)}, tr, bk) == []


def test_two_slots_same_incident_need_distinct_units():
    p, *_ = build([incident("I1", [req(), req()])], [unit("A1"), unit("A2")], {("B1", 1): 5})
    assert not p.compatible(0, ("A1",), 1, ("A1",))
    assert p.compatible(0, ("A1",), 1, ("A2",))


def test_rescue_capacity_single_ten_and_joint_five_pair():
    teams = [unit("R10", "rescue", caps=("general",), team=10),
             unit("R5a", "rescue", caps=("general",), team=5),
             unit("R5b", "rescue", caps=("general",), team=5)]
    inc = incident("I1", [req("rescue", persons=10)])
    p, tr, bk = build([inc], teams, {("B1", 1): 5}, joint_rescue=True)
    dom = set(p.slots[0].domain0)
    assert ("R10",) in dom and ("R5a", "R5b") in dom and ("R5a",) not in dom
    assert validate(p, {0: ("R5a", "R5b")}, tr, bk) == []
    p2, tr2, bk2 = build([inc], teams, {("B1", 1): 5}, joint_rescue=False)
    assert p2.slots[0].domain0 == [("R10",)]
    assert "capacity" in _names(validate(p2, {0: ("R5a", "R5b")}, tr2, bk2))


def test_priority_precedence_constraint():
    # high-priority slot can only use A1; low-priority slot takes A1 while high is ⊥ → violation
    p, tr, bk = build([incident("H", [req()], priority="super_emergency", window=30),
                       incident("L", [req()], priority="less_urgent", node=2, window=120)],
                      [unit("A1"), unit("A2", base="B2")],
                      {("B1", 1): 5, ("B1", 2): 5, ("B2", 2): 5})
    hi = next(s.idx for s in p.slots if s.incident == "H")
    lo = next(s.idx for s in p.slots if s.incident == "L")
    assert not p.compatible(hi, (), lo, ("A1",))
    assert p.compatible(hi, (), lo, ("A2",))
    assert "priority_precedence" in _names(validate(p, {hi: (), lo: ("A1",)}, tr, bk))


def test_budget_cap():
    p, tr, bk = build([incident("I1", [req()]), incident("I2", [req()], node=2)],
                      [unit("A1"), unit("A2")], {("B1", 1): 5, ("B1", 2): 5}, budget=15.0)
    # each unit costs 10 + 1/km × 2.5 km = 12.5 → two units exceed 15
    assert "budget" in _names(validate(p, {0: ("A1",), 1: ("A2",)}, tr, bk))
