"""Turn a solver assignment into per-slot rows, explanations and the §9.2 metrics."""

from __future__ import annotations

from collections import defaultdict

from app.csp.ac3 import AC3Result
from app.csp.model import PRIORITIES, CSPProblem, Value

REASON_TEXT = {
    "unavailable": "unavailable", "capability": "missing capability", "capacity":
    "insufficient capacity/team size", "unreachable": "no route (road closed/flooded)",
    "deadline": "cannot arrive within window", "domain_cap": "beyond candidate cap",
}


def explain_unassigned(p: CSPProblem, i: int, assignment: dict[int, Value],
                       ac3: AC3Result | None) -> str:
    s = p.slots[i]
    inc = p.incidents[s.incident]
    need = s.req.rtype + (f" [{', '.join(sorted(s.req.capabilities))}]" if s.req.capabilities else "")
    if s.req.persons:
        need += f" ({s.req.persons} persons)"
    if not s.domain0:
        parts = [f"{n} {REASON_TEXT.get(r, r)}" for r, n in sorted(s.eliminated.items()) if n]
        detail = "; ".join(parts) if parts else "no unit of this type exists"
        return (f"No eligible {need} can reach within the {inc.window_minutes:.0f}-min window "
                f"({detail}).")
    if ac3 is not None and not any(ac3.domains[i]):
        return (f"AC-3 pruned all {len(s.domain0)} candidate(s): each is required by a "
                f"higher-priority slot with no alternative during an overlapping interval.")
    holders: dict[str, list[int]] = defaultdict(list)
    for j, v in assignment.items():
        for r in v:
            holders[r].append(j)

    def blocking(r: str) -> str | None:
        for j in holders.get(r, ()):
            if p.overlap(r, s.incident, p.slots[j].incident):
                return p.slots[j].id
        return None

    busy, free = [], []
    for v in s.domain0:
        taken = [(r, b) for r in v if (b := blocking(r))]
        (busy if taken else free).append((v, taken))
    if not free:
        sample = ", ".join(f"{t[0][0]}→{t[0][1]}" for _, t in busy[:3])
        return (f"All {len(s.domain0)} feasible candidate(s) are committed to overlapping "
                f"assignments (e.g. {sample}).")
    if p.budget is not None:
        return "Feasible candidates exist but assigning one would exceed the budget cap."
    return ("Feasible candidates remained but the solver's limit was reached before this slot "
            "could be improved (best allocation found is reported).")


def analyse(p: CSPProblem, assignment: dict[int, Value] | None, ac3: AC3Result | None,
            total_units_available: int) -> dict:
    if assignment is None:
        return {"rows": [], "metrics": {"solution_found": False}}
    rows = []
    by_inc: dict[str, list[bool]] = defaultdict(list)
    used_units: set[str] = set()
    travel_list, km_total, cost_total = [], 0.0, 0.0
    for s in p.slots:
        v = assignment.get(s.idx, ())
        served = bool(v)
        by_inc[s.incident].append(served)
        row = {"slot_id": s.id, "incident": s.incident, "resource_type": s.req.rtype,
               "priority": s.priority, "rank": s.rank, "units": list(v), "status":
               "assigned" if served else "unassigned", "travel_minutes": None,
               "distance_km": None, "cost": None, "reason": None,
               "domain_size_initial": len(s.domain0),
               "domain_size_after_ac3": sum(1 for x in ac3.domains[s.idx] if x) if ac3 else None}
        if served:
            info = s.info[v]
            row.update(travel_minutes=round(info.travel_min, 2), distance_km=round(info.km, 3),
                       cost=round(info.cost, 2))
            row["reason"] = (f"Selected {'+'.join(v)}: arrives in {info.travel_min:.1f} min "
                             f"(window {p.incidents[s.incident].window_minutes:.0f} min)")
            travel_list.append(info.travel_min)
            km_total += info.km
            cost_total += info.cost
            used_units.update(v)
        else:
            row["reason"] = explain_unassigned(p, s.idx, assignment, ac3)
        rows.append(row)

    inc_status = {}
    for code, flags in by_inc.items():
        inc_status[code] = "served" if all(flags) else ("partial" if any(flags) else "unserved")
    n_inc = len(p.incidents)
    n_slots = len(p.slots)
    filled = sum(1 for r in rows if r["status"] == "assigned")
    per_pri = {}
    for pr in PRIORITIES:
        codes = [c for c, inc in p.incidents.items() if inc.priority == pr]
        per_pri[pr] = {
            "incidents": len(codes),
            "fully_served_within_window": sum(1 for c in codes if inc_status.get(c) == "served"),
            "slots": sum(1 for s in p.slots if s.priority == pr),
            "slots_filled": sum(1 for r in rows if r["priority"] == pr and r["status"] == "assigned"),
        }
    unmet_reasons: dict[str, int] = defaultdict(int)
    for r in rows:
        if r["status"] == "unassigned":
            key = r["reason"].split(":")[0].split("(")[0].strip()[:60]
            unmet_reasons[key] += 1
    unmet, travel = p.objective(assignment)
    metrics = {
        "solution_found": True,
        "incidents_total": n_inc,
        "incidents_fully_served": sum(1 for s in inc_status.values() if s == "served"),
        "incidents_partial": sum(1 for s in inc_status.values() if s == "partial"),
        "incidents_unserved": sum(1 for s in inc_status.values() if s == "unserved"),
        "incidents_fully_served_pct": round(100 * sum(1 for s in inc_status.values()
                                                      if s == "served") / n_inc, 2) if n_inc else 0,
        "slots_total": n_slots,
        "slots_filled": filled,
        "slots_unmet": n_slots - filled,
        "slots_filled_pct": round(100 * filled / n_slots, 2) if n_slots else 0,
        "priority": per_pri,
        "unmet_weight": unmet,
        "total_travel_minutes": round(travel, 2),
        "avg_travel_minutes": round(sum(travel_list) / len(travel_list), 2) if travel_list else 0,
        "total_route_km": round(km_total, 2),
        "avg_route_km": round(km_total / len(travel_list), 3) if travel_list else 0,
        "total_cost": round(cost_total, 2),
        "units_used": len(used_units),
        "units_available": total_units_available,
        "utilization_pct": round(100 * len(used_units) / total_units_available, 2)
        if total_units_available else 0,
        "unmet_reason_counts": dict(unmet_reasons),
    }
    return {"rows": rows, "incident_status": inc_status, "metrics": metrics}
