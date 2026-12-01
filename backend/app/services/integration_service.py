"""Assignment 3 - Integrated Emergency Simulation (Assignment 2 allocation -> adversarial routing).

READ-ONLY with respect to Assignment 2
--------------------------------------
* Allocation results are read from Assignment 2's own tables through its existing helpers
  (``committed_runs`` / ``committed_assignments``) or from one stored ``ExperimentRun``.
  Only SELECTs are issued; no Assignment 2 row is inserted, updated or deleted.
* Source = the assigned unit's base vertex (``ResourceBase.node_id``), destination = the
  incident's vertex (``Incident.node_id``). Assignment 3's ``full`` game graph is built from the
  same ``RoadGraph`` with identical vertex ids, so these are exactly the vertices Assignment 2
  routed on - nothing is re-snapped, hardcoded or generated.
* Assignment 2 road closures (``RoadCondition`` kind ``closure``) are carried into the game as
  segments that are closed from the start (known to everyone, not a disruption).
* Reassignment is evaluated with Assignment 2's UNCHANGED CSP pipeline (``build_problem`` ->
  AC-3 -> solver -> validator via ``run_pipeline``) on an in-memory problem: the failed slot(s)
  of the incident, the units that are free under the chosen allocation, and Assignment 2's road
  conditions plus the closures the coordinator learned during the adversarial episode. The
  result is a RECOMMENDATION only: it is never persisted and never committed.
* Integrated runs are stored in Assignment 3's own ``a3_runs`` table (kind ``integrated``).
"""

from __future__ import annotations

import time
from collections import defaultdict

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

# Assignment 2 modules - imported and CALLED only, never modified
from app.csp.builder import build_problem, slot_label
from app.csp.engine import run_pipeline
from app.csp.model import BuildConfig, IncidentSpec, Unit
from app.models.entities import Assignment, ExperimentRun, Incident, Resource, Scenario
from app.routing.graph import get_graph
from app.routing.travel import compute_travel_table
from app.services.allocation_service import default_limits
from app.services.allocation_state import committed_assignments, committed_runs
from app.services.scenario_service import get_scenario, road_conditions
from app.simulation.profiles import expand_requirements, sim_config

# Assignment 3 modules - reused unchanged
from app.disruption.scenarios import SCENARIOS
from app.experiments.episode import _r, play
from app.graph import game_graph as ggm
from app.graph.game_graph import GameGraph
from app.graph.objective import Weights
from app.graph.road_state import generate_base
from app.schemas.integration import IntegratedRequest, IntegratedRoadsRequest
from app.search.engine import ALGORITHM_LABEL, SearchConfig
from app.search.game import AdversarialGame, GameConfig, GameState
from app.services import adversarial_service as a3svc

GRAPH = "full"  # integrated mode always runs on the full Dhaka network (A2's vertex ids)
BASELINE_ALGORITHM = "alphabeta"  # exact (same value as Minimax); MIN never acts in a baseline


# ---------------------------------------------------------------------- game with A2 closures
class IntegratedGame(AdversarialGame):
    """The standalone game, unchanged, except that the initial state already contains the
    Assignment 2 scenario's road closures in both layers (they are real and publicly known)."""

    def __init__(self, *args, preclosed: tuple[int, ...] = (), **kwargs):
        super().__init__(*args, **kwargs)
        self.preclosed = tuple(preclosed)

    def initial_state(self) -> GameState:
        s = super().initial_state()
        if self.preclosed:
            ov = {e: self.base.cond(e)._replace(blocked=True) for e in self.preclosed}
            s.act, s.rep = ov, dict(ov)
        return s


# ---------------------------------------------------------------------- A2 reads (SELECT only)
def _a2_config(sc: Scenario) -> dict:
    return {**sim_config(), **(sc.config or {})}  # same merge Assignment 2 uses


def _source_rows(db: Session, sc: Scenario, run_id: int | None) -> tuple[dict, dict]:
    """incident code -> Assignment rows, plus a description of where they came from."""
    if run_id is None:
        runs = committed_runs(db, sc.id)
        rows = committed_assignments(runs)
        return rows, {"kind": "committed", "run_ids": [r.id for r in runs],
                      "label": "Committed (dispatched) assignments"}
    run = db.get(ExperimentRun, run_id)
    if run is None or run.scenario_id != sc.id:
        raise HTTPException(404, f"Assignment 2 run {run_id} not found in scenario {sc.id}")
    rows: dict[str, list[Assignment]] = defaultdict(list)
    for a in run.assignments:
        rows[a.incident_code].append(a)
    return dict(rows), {"kind": "run", "run_ids": [run.id], "committed": run.committed,
                        "algorithm": run.algorithm, "feasible": run.feasible,
                        "label": f"Run #{run.id} ({run.algorithm}"
                                 f"{', committed' if run.committed else ', proposal'})"}


def _busy_units(rows: dict[str, list[Assignment]]) -> set[str]:
    return {c for rs in rows.values() for a in rs if a.status == "assigned"
            for c in a.resource_codes}


def _unit_info(r: Resource) -> dict:
    g = get_graph()
    n = r.base.node_id
    return {"code": r.code, "rtype": r.rtype, "state": r.state, "base_id": r.base_id,
            "base_name": r.base.name, "base_kind": r.base.kind, "base_source": r.base.source,
            "base_latlon": [r.base.lat, r.base.lon], "node": n, "node_latlon": [g.lat[n], g.lon[n]],
            "capabilities": r.capabilities, "team_size": r.team_size, "capacity": r.capacity}


def _incident_info(inc: Incident, windows: dict) -> dict:
    g = get_graph()
    n = inc.node_id
    return {"code": inc.code, "category": inc.category, "severity": inc.severity,
            "priority": inc.priority, "status": inc.status, "location_label": inc.location_label,
            "latlon": [inc.lat, inc.lon], "node": n, "node_latlon": [g.lat[n], g.lon[n]],
            "reported_minute": inc.reported_minute, "service_minutes": inc.service_minutes,
            "window_minutes": windows[inc.priority], "requirements": inc.requirements}


def sources(db: Session) -> list[dict]:
    """Assignment 2 scenarios and their stored runs (what integrated mode can read)."""
    out = []
    for sc in db.scalars(select(Scenario).order_by(Scenario.id.desc())):
        runs = list(db.scalars(select(ExperimentRun).where(ExperimentRun.scenario_id == sc.id)
                               .order_by(ExperimentRun.id.desc()).limit(30)))
        out.append({
            "id": sc.id, "name": sc.name, "scale": sc.scale, "incidents": len(sc.incidents),
            "committed_runs": [r.id for r in runs if r.committed],
            "runs": [{"id": r.id, "algorithm": r.algorithm, "committed": r.committed,
                      "feasible": r.feasible, "created_at": r.created_at.isoformat(),
                      "slots_filled": (r.metrics or {}).get("slots_filled")} for r in runs],
        })
    return out


def allocations(db: Session, scenario_id: int, run_id: int | None) -> dict:
    """Emergencies with at least one assigned unit in the chosen allocation, with the source
    (unit base) and destination (incident) taken from the Assignment 2 records."""
    sc = get_scenario(db, scenario_id)
    windows = _a2_config(sc)["response_windows_minutes"]
    rows, src = _source_rows(db, sc, run_id)
    incs = {i.code: i for i in sc.incidents}
    res = {r.code: r for r in sc.resources}
    order = {"super_emergency": 0, "emergency": 1, "less_urgent": 2}
    emergencies = []
    for code, rs in rows.items():
        inc = incs.get(code)
        if inc is None:
            continue
        slots = []
        for a in sorted(rs, key=lambda a: a.rank):
            slots.append({
                "slot_id": a.slot_id, "resource_type": a.resource_type, "status": a.status,
                "a2_travel_minutes": a.travel_minutes, "a2_distance_km": a.distance_km,
                "a2_reason": a.reason, "run_id": a.run_id,
                "units": [_unit_info(res[c]) for c in a.resource_codes if c in res],
            })
        if not any(s["units"] for s in slots):
            continue
        emergencies.append({"incident": _incident_info(inc, windows), "slots": slots})
    emergencies.sort(key=lambda e: (order.get(e["incident"]["priority"], 9),
                                    e["incident"]["reported_minute"], e["incident"]["code"]))
    return {"scenario": {"id": sc.id, "name": sc.name}, "source": src,
            "emergencies": emergencies, "simulated": True}


# ---------------------------------------------------------------------- helpers
def _full_graph() -> GameGraph:
    return a3svc.graph(GRAPH)


def _closures_local(gg: GameGraph, sc: Scenario) -> tuple[int, ...]:
    """A2 closure edge ids (RoadGraph ids) -> local game-graph edge ids."""
    closed = road_conditions(sc).closed_edges  # a fresh object built by A2's own reader
    if not closed:
        return ()
    inv = {ge: le for le, ge in enumerate(gg.gedge or [])}
    return tuple(sorted(inv[e] for e in closed if e in inv))


def _gcfg(req, gg: GameGraph, s: int, t: int) -> GameConfig:
    return GameConfig(max_branch=getattr(req, "max_branch", 3),
                      n_targets=getattr(req, "n_targets", 2),
                      disruption_budget=getattr(req, "disruption_budget", 4),
                      leg_m=getattr(req, "leg_m", None) or a3svc.default_leg(gg, s, t))


def _build(gg, scenario, seed, W, gcfg, s, t, preclosed) -> IntegratedGame:
    base = generate_base(gg, scenario.profile, seed, focus=(s, t))
    return IntegratedGame(gg, base, W, scenario, gcfg, source=s, target=t, preclosed=preclosed)


def _resolve(db: Session, scenario_id: int, run_id: int | None, incident_code: str):
    sc = get_scenario(db, scenario_id)
    rows, src = _source_rows(db, sc, run_id)
    inc = next((i for i in sc.incidents if i.code == incident_code), None)
    if inc is None:
        raise HTTPException(404, f"Incident {incident_code} not in scenario {scenario_id}")
    if incident_code not in rows:
        raise HTTPException(422, f"{incident_code} has no allocation in {src['label']}")
    return sc, rows, src, inc


# ---------------------------------------------------------------------- map layer
def roads(db: Session, req: IntegratedRoadsRequest) -> dict:
    sc, rows, _, inc = _resolve(db, req.scenario_id, req.run_id, req.incident_code)
    res = next((r for r in sc.resources if r.code == req.unit), None)
    if res is None or not any(req.unit in a.resource_codes for a in rows[inc.code]):
        raise HTTPException(422, f"{req.unit} is not assigned to {inc.code} in this allocation")
    gg = _full_graph()
    s, t = res.base.node_id, inc.node_id
    pre = _closures_local(gg, sc) if req.carry_a2_closures else ()
    game = _build(gg, SCENARIOS[req.disruption_scenario], req.seed, Weights(), GameConfig(), s, t, pre)
    base = game.base
    m = max(900.0, 0.45 * gg.dist_m(s, t))
    x0, x1 = min(gg.x[s], gg.x[t]) - m, max(gg.x[s], gg.x[t]) + m
    y0, y1 = min(gg.y[s], gg.y[t]) - m, max(gg.y[s], gg.y[t]) + m
    inside = [e for e in range(gg.n_edges)
              if x0 <= (gg.x[gg.eu[e]] + gg.x[gg.ev[e]]) / 2 <= x1
              and y0 <= (gg.y[gg.eu[e]] + gg.y[gg.ev[e]]) / 2 <= y1]
    if len(inside) > req.limit:
        inside.sort(key=lambda e: (gg.ecls[e] in ("service", "living_street", "residential"),
                                   -gg.elen[e]))
        inside = inside[: req.limit]
    edges = [{"id": e, "coords": gg.edge_coords(e), "cls": gg.ecls[e], "name": gg.ename[e],
              "len": round(gg.elen[e], 1), "oneway": gg.oneway[e], "c": base.c[e],
              "w": base.w[e], "d": base.d[e], "s": base.s[e]} for e in inside]
    return {"graph": gg.info(), "scenario": req.disruption_scenario, "seed": req.seed,
            "profile": base.profile, "source": s, "target": t,
            "source_latlon": [gg.lat[s], gg.lon[s]], "target_latlon": [gg.lat[t], gg.lon[t]],
            "leg_m_default": a3svc.default_leg(gg, s, t), "edges": edges,
            "clipped_to_operating_area": True, "edges_total": gg.n_edges,
            "a2_closures": [{"edge": e, "coords": gg.edge_coords(e)} for e in pre],
            "simulated": True}


# ---------------------------------------------------------------------- reassignment (A2 CSP)
def evaluate_reassignment(sc: Scenario, inc: Incident, failed_slot_ids: list[str],
                          excluded_units: set[str], learned_closures_global: set[int],
                          algorithm: str) -> dict:
    """Ask Assignment 2's unchanged CSP pipeline whether another unit can take over the failed
    slot(s). In memory only: nothing is persisted or committed."""
    t0 = time.perf_counter()
    cfg = _a2_config(sc)
    windows = cfg["response_windows_minutes"]
    reqs = expand_requirements(inc.requirements)
    per_type: dict[str, int] = {}
    keep = []
    for req in reqs:  # same numbering rule as A2's builder -> same slot ids
        per_type[req.rtype] = per_type.get(req.rtype, 0) + 1
        sid = f"{inc.code}/{slot_label(req, per_type[req.rtype])}"
        if sid in failed_slot_ids:
            keep.append((req, sid))
    if not keep:
        return {"evaluated": False, "note": "The failed slot ids do not match the incident's requirements."}
    # the filtered problem renumbers labels per type; map them back to the original slot ids
    renum: dict[str, str] = {}
    cnt: dict[str, int] = {}
    for req, sid in keep:
        cnt[req.rtype] = cnt.get(req.rtype, 0) + 1
        renum[f"{inc.code}/{slot_label(req, cnt[req.rtype])}"] = sid
    spec = IncidentSpec(code=inc.code, category=inc.category, priority=inc.priority,
                        t_minutes=inc.reported_minute, node=inc.node_id,
                        service_minutes=inc.service_minutes, window_minutes=windows[inc.priority],
                        slots=[r for r, _ in keep])
    resources = sorted(sc.resources, key=lambda r: r.code)
    units = [Unit(code=r.code, rtype=r.rtype, base_id=r.base_id,
                  capabilities=frozenset(r.capabilities), capacity=r.capacity,
                  team_size=r.team_size,
                  state="unavailable" if r.code in excluded_units else r.state,
                  cost_base=r.cost_base, cost_per_km=r.cost_per_km) for r in resources]
    cond = road_conditions(sc)  # fresh object; the closures learned in the episode are added
    cond.closed_edges |= learned_closures_global
    base_nodes = {r.base_id: r.base.node_id for r in resources}
    table = compute_travel_table(get_graph(), cond, base_nodes, {inc.node_id})
    bcfg = BuildConfig(turnout_minutes=cfg["turnout_minutes"], max_domain=cfg["max_domain"],
                       allow_partial=True, joint_rescue=cfg["joint_rescue"],
                       budget=cfg.get("budget"))
    p = build_problem([spec], units, table.forward, table.back_minutes, bcfg)
    n_avail = sum(1 for u in units if u.state == "available")
    out = run_pipeline(p, algorithm, default_limits(), table.forward, table.back_minutes, n_avail)
    rows = []
    for row in out["analysis"].get("rows", []):
        row = dict(row)
        row["slot_id"] = renum.get(row["slot_id"], row["slot_id"])
        rows.append(row)
    found = [r for r in rows if r["status"] == "assigned"]
    return {
        "evaluated": True, "persisted": False, "committed": False,
        "interface": "Assignment 2 CSP pipeline (build_problem -> AC-3 -> "
                     f"{algorithm} -> validator), unchanged, in memory",
        "algorithm": algorithm, "feasible": out["feasible"], "violations": out["violations"],
        "slots": rows,
        "recommendation": ("reassign" if found and len(found) == len(rows) else
                           "partial_reassignment" if found else "no_alternative"),
        "excluded_units": sorted(excluded_units),
        "learned_closures": len(learned_closures_global),
        "ac3": out["ac3"].summary() if out.get("ac3") is not None else None,
        "solver_stats": {k: v for k, v in out["solver_stats"].items()
                         if isinstance(v, (int, float, str, bool)) or v is None},
        "units_available": n_avail,
        "runtime_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


# ---------------------------------------------------------------------- simulation
def _episode_record(gg, game, scenario, alg, scfg, gcfg, W, policy, seed) -> dict:
    out = {"graph": gg.info(), "scenario": scenario.as_dict(), "algorithm": alg,
           "algorithm_label": ALGORITHM_LABEL[alg], "search_config": scfg.as_dict(),
           "game_config": gcfg.as_dict(), "weights": W.as_dict(),
           "disruption_params": game.dp.as_dict(), "disruption_policy": policy, "seed": seed,
           "source": game.source, "target": game.target,
           "source_latlon": [gg.lat[game.source], gg.lon[game.source]],
           "target_latlon": [gg.lat[game.target], gg.lon[game.target]], "simulated": True}
    out.update(play(game, alg, scfg, policy, seed, record=True))
    return out


def _histories(ep: dict) -> dict:
    """Disruption events, adversary / coordinator decisions and rerouting history from turns."""
    adversary, coordinator, disruptions, reroutes = [], [], [], []
    last_min = None
    for t in ep["turns"]:
        if t["player"] == "MIN":
            row = {"turn": t["turn"], "action": t["kind"], "label": t.get("label"),
                   "variant": t.get("variant"), "road": t.get("edge_name"),
                   "layer": t.get("layer"), "misleading": t.get("misleading", False),
                   "stretch_m": t.get("stretch_m")}
            adversary.append(row)
            if t["kind"] != "no_disruption":
                disruptions.append({**row, "before": t.get("before"), "after": t.get("after"),
                                    "edge_coords": t.get("edge_coords")})
                last_min = row
            continue
        row = {"turn": t["turn"], "decision": t["kind"], "estimated_utility": t["estimated_utility"],
               "planned_estimated_cost": t["planned_route_estimated_cost"],
               "planned_actual_cost": t["planned_route_actual_cost"], "leg_km": t["leg_km"],
               "nodes_visited": t["stats"]["nodes_visited"], "runtime_ms": t["stats"]["runtime_ms"],
               "drove_misreported": len(t["misreported_segments_driven"]),
               "position_after_latlon": t.get("position_after_latlon")}
        coordinator.append(row)
        if t["kind"] in ("reroute", "alternative"):
            reroutes.append({**row, "after_disruption": last_min,
                             "route_coords": t.get("planned_route_coords")})
    return {"adversary_decisions": adversary, "coordinator_decisions": coordinator,
            "disruption_events": disruptions, "rerouting_history": reroutes}


def _learned_closures_global(gg: GameGraph, ep: dict) -> set[int]:
    out = set()
    for o in ep.get("final_overrides") or []:
        if o["reported"]["blocked"] and gg.gedge is not None:
            out.add(gg.gedge[o["edge"]])
    return out


def simulate(db: Session, req: IntegratedRequest) -> dict:
    t_start = time.perf_counter()
    sc, rows, src, inc = _resolve(db, req.scenario_id, req.run_id, req.incident_code)
    cfg = _a2_config(sc)
    windows, turnout = cfg["response_windows_minutes"], float(cfg["turnout_minutes"])
    res = {r.code: r for r in sc.resources}
    # vehicles = every (slot, unit) of this incident in the chosen allocation
    vehicles = [(a, res[c]) for a in sorted(rows[inc.code], key=lambda a: a.rank)
                if a.status == "assigned" for c in a.resource_codes if c in res]
    if req.units:
        vehicles = [(a, r) for a, r in vehicles if r.code in set(req.units)]
    if not vehicles:
        raise HTTPException(422, f"{inc.code} has no assigned unit in {src['label']}")
    gg = _full_graph()
    pre = _closures_local(gg, sc) if req.carry_a2_closures else ()
    scenario = SCENARIOS[req.disruption_scenario]
    W = Weights(**req.weights.model_dump())
    busy = _busy_units(rows)
    window = float(windows[inc.priority])
    out_vehicles = []
    for a, unit in vehicles:
        s, t = unit.base.node_id, inc.node_id
        if s == t:
            raise HTTPException(422, f"{unit.code}'s base and {inc.code} share a road vertex")
        gcfg = _gcfg(req, gg, s, t)
        bgame = _build(gg, scenario.baseline(), req.seed, W, gcfg, s, t, pre)
        bscfg = SearchConfig(depth=req.depth, time_limit_s=req.time_limit_s)
        b = play(bgame, BASELINE_ALGORITHM, bscfg, req.policy, req.seed, record=True)
        b_arrival = turnout + (b["final_route"]["actual_minutes"] or 0.0)
        baseline = {"algorithm": BASELINE_ALGORITHM, "termination": b["termination"],
                    "reached_destination": b["reached_destination"],
                    "final_route": b["final_route"], "reroutes": b["reroutes"],
                    "totals": b["totals"], "arrival_minutes": _r(b_arrival, 2)}
        per_alg = {}
        for alg in req.algorithms:
            scfg = SearchConfig(depth=req.depth, rollouts=req.rollouts, uct_c=req.uct_c,
                                time_limit_s=req.time_limit_s)
            game = _build(gg, scenario, req.seed, W, gcfg, s, t, pre)
            ep = _episode_record(gg, game, scenario, alg, scfg, gcfg, W, req.policy, req.seed)
            ep["baseline"] = {k: baseline[k] for k in ("termination", "final_route", "reroutes", "totals")}
            fa, fb = ep["final_route"]["actual_cost"], b["final_route"]["actual_cost"]
            ep["comparison"] = {
                "baseline_actual_cost": fb, "adversarial_actual_cost": fa,
                "cost_increase": _r(fa - fb) if fa is not None and fb is not None else None,
                "cost_increase_pct": _r(100 * (fa - fb) / fb, 2) if fa and fb else None,
                "baseline_estimated_utility": b["final_route"]["estimated_utility"],
                "adversarial_estimated_utility": ep["final_route"]["estimated_utility"],
                "estimated_utility_change": _r((ep["final_route"]["estimated_utility"] or 0)
                                               - (b["final_route"]["estimated_utility"] or 0)),
            }
            arrival = turnout + (ep["final_route"]["actual_minutes"] or 0.0)
            reached = ep["reached_destination"]
            # A2 and A3 use different travel-time models (A3 adds simulated congestion /
            # waterlogging / damage to every road), so raw A3 minutes are not compared with the
            # A2 window. The adversary's effect is isolated as the delay against A3's own
            # no-disruption baseline (same seed, same model) and added to A2's planned arrival.
            delay = arrival - b_arrival if reached and b["reached_destination"] else None
            planned = a.travel_minutes
            projected = planned + delay if planned is not None and delay is not None else None
            if not reached:
                status = "failed"
                why = ("No feasible route remained after the disruptions" if ep["termination"] == "no_route"
                       else "Stopped at the turn limit before reaching the emergency")
            elif projected is not None and projected > window + 1e-9:
                status = "late"
                why = (f"Disruptions added {delay:.1f} min: A2 planned arrival {planned:.1f} min "
                       f"becomes {projected:.1f} min, beyond the {window:.0f}-min "
                       f"{inc.priority.replace('_', ' ')} window")
            else:
                status = "served"
                why = (f"Reached the emergency; projected arrival {projected:.1f} / {window:.0f} min "
                       f"(A2 plan {planned:.1f} min + disruption delay {delay:.1f} min)"
                       if projected is not None else "Reached the emergency")
            completion = {"status": status, "reason": why,
                          "a2_planned_arrival_minutes": planned,
                          "disruption_delay_minutes": _r(delay, 2),
                          "projected_arrival_minutes": _r(projected, 2),
                          "window_minutes": window,
                          "sim_arrival_minutes": _r(arrival, 2),
                          "sim_baseline_arrival_minutes": _r(b_arrival, 2),
                          "termination": ep["termination"],
                          "needs_reassignment": status != "served"}
            reassign = None
            if completion["needs_reassignment"] and req.evaluate_reassignment:
                reassign = evaluate_reassignment(
                    sc, inc, [a.slot_id], busy | {unit.code},
                    _learned_closures_global(gg, ep), req.reassignment_algorithm)
            per_alg[alg] = {"episode": ep, "completion": completion,
                            "reassignment": reassign, **_histories(ep)}
        out_vehicles.append({
            "slot_id": a.slot_id, "resource_type": a.resource_type,
            "unit": _unit_info(unit), "joint_with": [c for c in a.resource_codes if c != unit.code],
            "a2": {"travel_minutes": a.travel_minutes, "distance_km": a.distance_km,
                   "reason": a.reason, "run_id": a.run_id},
            "source_node": s, "target_node": t, "baseline": baseline, "algorithms": per_alg,
        })
    comparison = []
    for alg in req.algorithms:
        vs = [v["algorithms"][alg] for v in out_vehicles]
        comparison.append({
            "algorithm": alg, "label": ALGORITHM_LABEL[alg],
            "served": sum(v["completion"]["status"] == "served" for v in vs),
            "late": sum(v["completion"]["status"] == "late" for v in vs),
            "failed": sum(v["completion"]["status"] == "failed" for v in vs),
            "vehicles": len(vs),
            "actual_cost": _r(sum(v["episode"]["final_route"]["actual_cost"] or 0 for v in vs)),
            "max_projected_arrival_minutes": _r(max(
                (v["completion"]["projected_arrival_minutes"] or 0) for v in vs), 2),
            "disruption_delay_minutes": _r(sum(
                v["completion"]["disruption_delay_minutes"] or 0 for v in vs), 2),
            "reroutes": sum(v["episode"]["reroutes"] for v in vs),
            "disruptions": sum(sum(v["episode"]["disruptions"].values()) for v in vs),
            "nodes_visited": sum(v["episode"]["totals"]["nodes_visited"] for v in vs),
            "nodes_expanded": sum(v["episode"]["totals"]["nodes_expanded"] for v in vs),
            "pruned_branches": sum(v["episode"]["totals"]["pruned_branches"] for v in vs),
            "rollouts": sum(v["episode"]["totals"]["rollouts"] for v in vs),
            "search_ms": _r(sum(v["episode"]["totals"]["runtime_ms"] for v in vs), 1),
        })
    statuses = [v["algorithms"][alg]["completion"]["status"]
                for v in out_vehicles for alg in req.algorithms]
    out = a3svc.clean({
        "result_source": "live", "mode": "integrated", "simulated": True,
        "scenario": {"id": sc.id, "name": sc.name}, "allocation_source": src,
        "incident": _incident_info(inc, windows),
        "disruption_scenario": scenario.as_dict(), "policy": req.policy, "seed": req.seed,
        "algorithms": req.algorithms, "depth": req.depth, "rollouts": req.rollouts,
        "a2_closures_carried": len(pre), "turnout_minutes": turnout,
        "vehicles": out_vehicles, "comparison": comparison,
        "emergency_status": ("served" if all(x == "served" for x in statuses) else
                             "failed" if all(x == "failed" for x in statuses) else "at_risk"),
        "wall_ms": round((time.perf_counter() - t_start) * 1000, 1),
    })
    summary = {"incident": inc.code, "a2_scenario": sc.id, "allocation": src["label"],
               "vehicles": len(out_vehicles), "comparison": out["comparison"],
               "emergency_status": out["emergency_status"]}
    out["run_id"] = a3svc._store(db, "integrated", GRAPH, req.disruption_scenario,
                                 ",".join(req.algorithms), req.seed, out["wall_ms"],
                                 req.model_dump(), summary, out)
    return out
