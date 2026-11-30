"""Independent server-side re-validation of an allocation against every hard constraint.

It deliberately does **not** reuse the solver's domains, cached intervals or value info. It
recomputes unary feasibility and busy intervals from the raw incidents, units and routing
table. A result is reported as feasible only if this returns no violations.
"""

from __future__ import annotations

from collections import defaultdict

from app.csp.builder import BackFn, TravelFn, unit_unary_reason
from app.csp.model import PRIORITY_ORDER, BuildConfig, CSPProblem, Value


def validate(p: CSPProblem, assignment: dict[int, Value], travel: TravelFn, back: BackFn,
             cfg: BuildConfig | None = None) -> list[dict]:
    cfg = cfg or p.config
    v_out: list[dict] = []

    def viol(constraint: str, slot: str, detail: str) -> None:
        v_out.append({"constraint": constraint, "slot": slot, "detail": detail})

    def busy(unit_code: str, inc_code: str) -> tuple[float, float] | None:
        u = p.units[unit_code]
        inc = p.incidents[inc_code]
        go = travel(u.base_id, inc.node)
        if go is None:
            return None
        ret = back(u.base_id, inc.node)
        ret = go[0] if ret is None else ret
        return inc.t_minutes, inc.t_minutes + cfg.turnout_minutes + go[0] + inc.service_minutes + ret

    usage: dict[str, list[tuple[int, str]]] = defaultdict(list)  # unit → [(slot idx, incident)]
    total_cost = 0.0
    for s in p.slots:
        if s.idx not in assignment:
            viol("completeness", s.id, "slot missing from assignment")
            continue
        v = assignment[s.idx]
        if not v:
            if not p.allow_partial:
                viol("demand_satisfaction", s.id, "UNASSIGNED not allowed in strict mode")
            continue
        inc = p.incidents[s.incident]
        if len(v) != len(set(v)):
            viol("no_overlap", s.id, "same unit listed twice in one value")
        for code in v:
            if code not in p.units:
                viol("existence", s.id, f"unknown unit {code}")
                continue
            u = p.units[code]
            tr = travel(u.base_id, inc.node)
            reason = unit_unary_reason(u, s.req, inc, tr, cfg, for_pair=len(v) > 1)
            if reason:
                name = {"unreachable": "road_accessibility", "deadline": "travel_time_deadline",
                        "unavailable": "availability"}.get(reason, reason)
                viol(name, s.id, f"unit {code}: {reason}")
            if tr is not None:
                total_cost += u.cost_base + u.cost_per_km * tr[1]
            usage[code].append((s.idx, s.incident))
        if s.req.rtype == "rescue" and s.req.persons:
            persons = sum(p.units[c].team_size for c in v if c in p.units)
            if persons < s.req.persons:
                viol("capacity", s.id, f"{persons} persons < required {s.req.persons}")
            if len(v) > 1 and not (cfg.joint_rescue and s.req.allow_joint):
                viol("capacity", s.id, "joint deployment not enabled")
        if len(v) > 2 or (len(v) == 2 and s.req.rtype != "rescue"):
            viol("type", s.id, "multi-unit value only allowed for joint rescue deployment")

    # No-overlap: same unit on two slots with intersecting busy intervals.
    for code, uses in usage.items():
        for a in range(len(uses)):
            for b in range(a + 1, len(uses)):
                (ia, inc_a), (ib, inc_b) = uses[a], uses[b]
                if inc_a == inc_b:
                    viol("no_overlap", p.slots[ib].id, f"{code} also on {p.slots[ia].id}")
                    continue
                ba, bb = busy(code, inc_a), busy(code, inc_b)
                if ba and bb and ba[0] < bb[1] and bb[0] < ba[1]:
                    viol("no_overlap", p.slots[ib].id,
                         f"{code} busy {ba[0]:.0f}-{ba[1]:.0f} on {p.slots[ia].id} overlaps "
                         f"{bb[0]:.0f}-{bb[1]:.0f}")

    # Priority precedence: an unserved slot must not have lost a usable unit to a
    # slot of a lower priority class in an overlapping interval.
    for s in p.slots:
        if assignment.get(s.idx) != ():
            continue
        inc = p.incidents[s.incident]
        for code, uses in usage.items():
            u = p.units[code]
            if code not in s.units0:  # units0 is only the *candidate list*; re-check it below
                continue
            if unit_unary_reason(u, s.req, inc, travel(u.base_id, inc.node), cfg,
                                 for_pair=s.req.rtype == "rescue") is not None:
                continue
            for j, inc_j in uses:
                if PRIORITY_ORDER[p.slots[j].priority] > PRIORITY_ORDER[s.priority]:
                    ba, bb = busy(code, s.incident), busy(code, inc_j)
                    if inc_j == s.incident or (ba and bb and ba[0] < bb[1] and bb[0] < ba[1]):
                        viol("priority_precedence", s.id,
                             f"unserved while lower-priority {p.slots[j].id} holds {code}")

    if p.budget is not None and total_cost > p.budget + 1e-6:
        viol("budget", "*", f"total cost {total_cost:.1f} > budget {p.budget:.1f}")
    return v_out
