"""Allocation orchestration: DB scenario → routing table → CSP → AC-3 → solver → validation →
persisted ExperimentRun / Assignment rows.  Commit applies a validated run transactionally."""

from __future__ import annotations

import os
import platform
import statistics
import sys
import time
import uuid
from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.csp.ac3 import AC3Result, ac3
from app.csp.builder import build_problem
from app.csp.engine import ALGORITHMS, run_pipeline
from app.csp.model import BuildConfig, CSPProblem, IncidentSpec, Unit
from app.csp.search_common import SearchLimits
from app.csp.validator import validate
from app.models.entities import Assignment, ExperimentRun, Incident, Resource, Scenario
from app.routing.graph import get_graph
from app.routing.travel import TravelTable, travel_cache
from app.services.allocation_state import ALLOCATABLE_STATUSES, incident_outcomes
from app.services.scenario_service import get_scenario, log_event, road_conditions, run_brief
from app.simulation.profiles import expand_requirements, sim_config


@dataclass
class Context:
    scenario: Scenario
    problem: CSPProblem
    table: TravelTable
    units_available: int
    routing_ms: float
    build_ms: float

    def travel(self, base: str, node: int):
        return self.table.forward(base, node)

    def back(self, base: str, node: int):
        return self.table.back_minutes(base, node)


def environment() -> dict:
    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "processor": platform.processor() or platform.machine(),
            "cpu_count": os.cpu_count()}


def build_context(db: Session, scenario_id: int) -> Context:
    sc = get_scenario(db, scenario_id)
    cfg = {**sim_config(), **(sc.config or {})}
    windows = cfg["response_windows_minutes"]
    g = get_graph()
    incidents = [i for i in sc.incidents if i.status in ALLOCATABLE_STATUSES]
    resources = sorted(sc.resources, key=lambda r: r.code)
    base_nodes = {r.base_id: r.base.node_id for r in resources}
    t0 = time.perf_counter()
    table = travel_cache.get(g, road_conditions(sc), base_nodes, {i.node_id for i in incidents})
    routing_ms = (time.perf_counter() - t0) * 1000
    specs = [IncidentSpec(code=i.code, category=i.category, priority=i.priority,
                          t_minutes=i.reported_minute, node=i.node_id,
                          service_minutes=i.service_minutes, window_minutes=windows[i.priority],
                          slots=expand_requirements(i.requirements))
             for i in sorted(incidents, key=lambda x: x.code)]
    units = [Unit(code=r.code, rtype=r.rtype, base_id=r.base_id,
                  capabilities=frozenset(r.capabilities), capacity=r.capacity,
                  team_size=r.team_size, state=r.state, cost_base=r.cost_base,
                  cost_per_km=r.cost_per_km) for r in resources]
    bcfg = BuildConfig(turnout_minutes=cfg["turnout_minutes"], max_domain=cfg["max_domain"],
                       allow_partial=True, joint_rescue=cfg["joint_rescue"],
                       budget=cfg.get("budget"))
    t1 = time.perf_counter()
    problem = build_problem(specs, units, table.forward, table.back_minutes, bcfg)
    build_ms = (time.perf_counter() - t1) * 1000
    return Context(sc, problem, table, sum(1 for u in units if u.state == "available"),
                   routing_ms, build_ms)


def ac3_report(ac: AC3Result, p: CSPProblem, full: bool = True) -> dict:
    out = {"summary": ac.summary(), "wipeouts": ac.wipeouts, "unary_wipeouts": ac.unary_wipeouts}
    if full:
        out["domains"] = [{"slot": s.id, "incident": s.incident, "type": s.req.rtype,
                           "priority": s.priority, "before": ac.size_before[s.idx],
                           "after": ac.size_after[s.idx], "eliminated": s.eliminated}
                          for s in p.slots]
        out["removal_log"] = ac.removal_log
    return out


def run_ac3(db: Session, scenario_id: int) -> dict:
    ctx = build_context(db, scenario_id)
    p = ctx.problem
    p.checks = 0
    ac = ac3(p)
    log_event(db, scenario_id, "ac3",
              f"AC-3: {ac.values_removed} values removed, {len(ac.wipeouts)} wipeouts, "
              f"{len(ac.unary_wipeouts)} slots with no eligible unit ({ac.time_ms:.1f} ms)")
    db.commit()
    rep = ac3_report(ac, p)
    rep["problem"] = {"variables": p.n, "incidents": len(p.incidents), "units": len(p.units),
                      "routing_ms": round(ctx.routing_ms, 2), "build_ms": round(ctx.build_ms, 2)}
    return rep


def default_limits(**over) -> SearchLimits:
    from app.config import settings
    lim = SearchLimits(time_limit_s=settings.solver_time_limit_s,
                       node_limit=settings.solver_node_limit,
                       max_iterations=settings.mc_max_iterations,
                       max_restarts=settings.mc_max_restarts)
    for k, v in over.items():
        if v is not None:
            setattr(lim, k, v)
    return lim


def _persist(db: Session, ctx: Context, result: dict, limits: SearchLimits,
             batch_id: str | None, ac3_ms: float) -> ExperimentRun:
    p = ctx.problem
    stats = result["solver_stats"]
    timings = {"routing_ms": round(ctx.routing_ms, 3), "build_ms": round(ctx.build_ms, 3),
               "ac3_ms": round(ac3_ms, 3), "solver_ms": stats.get("time_ms"),
               "total_ms": round(ctx.routing_ms + ctx.build_ms + result["pipeline_ms"], 3)}
    run = ExperimentRun(
        scenario_id=ctx.scenario.id, batch_id=batch_id, algorithm=result["algorithm"],
        seed=limits.seed, params={"time_limit_s": limits.time_limit_s,
                                  "node_limit": limits.node_limit,
                                  "max_iterations": limits.max_iterations,
                                  "max_restarts": limits.max_restarts,
                                  "variables": p.n, "incidents": len(p.incidents),
                                  "units": len(p.units), "budget": p.budget},
        feasible=result["feasible"], violations=result["violations"],
        ac3=ac3_report(result["ac3"], p, full=False), solver_stats=stats,
        metrics=result["analysis"]["metrics"], timings=timings, environment=environment(),
    )
    for row in result["analysis"]["rows"]:
        run.assignments.append(Assignment(
            slot_id=row["slot_id"], incident_code=row["incident"],
            resource_type=row["resource_type"], priority=row["priority"], rank=row["rank"],
            resource_codes=row["units"], status=row["status"],
            travel_minutes=row["travel_minutes"], distance_km=row["distance_km"],
            cost=row["cost"], domain_size_initial=row["domain_size_initial"],
            domain_size_after_ac3=row["domain_size_after_ac3"], reason=row["reason"] or ""))
    db.add(run)
    m = run.metrics
    msg = (f"{result['algorithm']}: {m.get('incidents_fully_served', 0)}/"
           f"{m.get('incidents_total', 0)} incidents fully served, "
           f"{m.get('slots_unmet', '?')} slots unmet, feasible={result['feasible']}")
    log_event(db, ctx.scenario.id, "allocation", msg)
    db.commit()
    db.refresh(run)
    return run


def solve(db: Session, scenario_id: int, algorithm: str, limits: SearchLimits,
          batch_id: str | None = None, ctx: Context | None = None,
          ac: AC3Result | None = None) -> ExperimentRun:
    if algorithm not in ALGORITHMS:
        raise HTTPException(422, f"algorithm must be one of {ALGORITHMS}")
    ctx = ctx or build_context(db, scenario_id)
    p = ctx.problem
    if ac is None:
        p.checks = 0
        ac = ac3(p)
    p.checks = 0
    result = run_pipeline(p, algorithm, limits, ctx.travel, ctx.back, ctx.units_available, ac)
    return _persist(db, ctx, result, limits, batch_id, ac.time_ms)


def compare(db: Session, scenario_id: int, seeds: list[int], limits: SearchLimits,
            algorithms: list[str] | None = None) -> dict:
    """Run every algorithm on the *same* context and AC-3 domains for each seed."""
    algorithms = algorithms or list(ALGORITHMS)
    ctx = build_context(db, scenario_id)
    ctx.problem.checks = 0
    ac = ac3(ctx.problem)
    batch = uuid.uuid4().hex[:12]
    runs: list[ExperimentRun] = []
    for seed in seeds:
        for alg in algorithms:
            lim = SearchLimits(**{**limits.__dict__, "seed": seed})
            runs.append(solve(db, scenario_id, alg, lim, batch, ctx, ac))
    return {"batch_id": batch, "runs": [run_brief(r) for r in runs],
            "aggregate": aggregate([run_brief(r) for r in runs])}


AGG_FIELDS = [
    ("timings", "solver_ms"), ("timings", "ac3_ms"), ("timings", "total_ms"),
    ("solver_stats", "nodes"), ("solver_stats", "constraint_checks"),
    ("solver_stats", "backtracks"), ("solver_stats", "backjumps"),
    ("solver_stats", "iterations"), ("solver_stats", "restarts"),
    ("solver_stats", "best_conflict_score"), ("solver_stats", "feasibility_rate"),
    ("metrics", "incidents_fully_served"), ("metrics", "incidents_fully_served_pct"),
    ("metrics", "slots_filled"), ("metrics", "slots_filled_pct"), ("metrics", "slots_unmet"),
    ("metrics", "unmet_weight"), ("metrics", "avg_travel_minutes"), ("metrics", "total_route_km"),
    ("metrics", "total_cost"), ("metrics", "utilization_pct"),
]


def aggregate(runs: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for alg in sorted({r["algorithm"] for r in runs}):
        rs = [r for r in runs if r["algorithm"] == alg]
        agg: dict = {"runs": len(rs), "feasible_runs": sum(1 for r in rs if r["feasible"]),
                     "violations_total": sum(len(r["violations"]) for r in rs)}
        for sec, key in AGG_FIELDS:
            vals = [r[sec].get(key) for r in rs if isinstance(r[sec].get(key), (int, float))]
            if vals:
                agg[key] = {"mean": round(statistics.fmean(vals), 4),
                            "std": round(statistics.pstdev(vals), 4) if len(vals) > 1 else 0.0,
                            "min": min(vals), "max": max(vals)}
        for pr in ("super_emergency", "emergency", "less_urgent"):
            vals = [r["metrics"]["priority"][pr]["fully_served_within_window"]
                    for r in rs if r["metrics"].get("priority")]
            if vals:
                agg[f"served_{pr}"] = {"mean": round(statistics.fmean(vals), 3),
                                       "std": round(statistics.pstdev(vals), 3) if len(vals) > 1 else 0.0}
        out[alg] = agg
    return out


def get_run(db: Session, run_id: int) -> ExperimentRun:
    run = db.get(ExperimentRun, run_id)
    if run is None:
        raise HTTPException(404, f"Run {run_id} not found")
    return run


def commit_run(db: Session, run_id: int) -> dict:
    """Apply a run's assignments to resource/incident state atomically.

    Safeguards: row locks on the scenario's resources (SELECT … FOR UPDATE on PostgreSQL),
    refusal if the run is infeasible or already committed, if any unit is no longer
    available, or if the scenario changed so that re-validation against the current data fails.
    """
    run = get_run(db, run_id)
    if run.committed:
        raise HTTPException(409, "Run already committed")
    if not run.feasible:
        raise HTTPException(409, "Refusing to commit an allocation that failed validation")
    sid = run.scenario_id
    locked = {r.code: r for r in db.scalars(
        select(Resource).where(Resource.scenario_id == sid).with_for_update())}
    ctx = build_context(db, sid)
    p = ctx.problem
    by_slot = {s.id: s.idx for s in p.slots}
    assignment = {}
    for a in run.assignments:
        if a.slot_id not in by_slot:
            raise HTTPException(409, f"Slot {a.slot_id} no longer pending – re-run allocation")
        assignment[by_slot[a.slot_id]] = tuple(a.resource_codes)
    if len(assignment) != p.n:
        raise HTTPException(409, "Scenario changed since this run – re-run allocation")
    violations = validate(p, assignment, ctx.travel, ctx.back)
    if violations:
        raise HTTPException(409, {"message": "Re-validation failed", "violations": violations[:20]})
    used = {c for v in assignment.values() for c in v}
    for code in used:
        if locked[code].state != "available":
            raise HTTPException(409, f"Unit {code} is no longer available")
    for code in used:
        locked[code].state = "assigned"
    outcomes = incident_outcomes(run.assignments)
    for inc in db.scalars(select(Incident).where(Incident.scenario_id == sid)):
        if inc.code in outcomes:
            inc.status = outcomes[inc.code]
    run.committed = True
    n_out = {s: sum(1 for v in outcomes.values() if v == s)
             for s in ("allocated", "partial", "unallocated")}
    log_event(db, sid, "dispatch",
              f"Run #{run.id} ({run.algorithm}) committed: {len(used)} units dispatched (simulated); "
              f"incidents {n_out['allocated']} allocated, {n_out['partial']} partial, "
              f"{n_out['unallocated']} unallocated")
    db.commit()
    return {"run_id": run.id, "committed": True, "units_dispatched": len(used),
            "incident_statuses": n_out}
