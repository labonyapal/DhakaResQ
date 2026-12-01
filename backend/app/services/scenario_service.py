"""Scenario lifecycle: generate, load from file, export, reset, delete, summarise."""

from __future__ import annotations

import json
import re
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.entities import (
    EventLog, ExperimentRun, Incident, Resource, ResourceBase, RoadCondition, Scenario,
)
from app.routing.conditions import RoadConditions
from app.services.allocation_state import (
    ALLOCATABLE_STATUSES, allocation_counts, committed_assignments, committed_runs,
    latest_proposal, proposal_issues,
)
from app.routing.graph import get_graph
from app.simulation.generator import GenParams, generate

SCENARIO_DIR = settings.data_dir / "scenarios"


def log_event(db: Session, scenario_id: int, kind: str, message: str) -> None:
    db.add(EventLog(scenario_id=scenario_id, kind=kind, message=message))


def get_scenario(db: Session, scenario_id: int) -> Scenario:
    sc = db.get(Scenario, scenario_id)
    if sc is None:
        raise HTTPException(404, f"Scenario {scenario_id} not found")
    return sc


def bases_as_dicts(db: Session) -> list[dict]:
    return [{"id": b.id, "kind": b.kind, "name": b.name, "lat": b.lat, "lon": b.lon,
             "node_id": b.node_id, "source": b.source, "osm_ref": b.osm_ref}
            for b in db.scalars(select(ResourceBase).order_by(ResourceBase.id))]


def create_from_definition(db: Session, d: dict) -> Scenario:
    g = get_graph()
    base_ids = {b.id for b in db.scalars(select(ResourceBase))}
    sc = Scenario(name=d["name"], scale=d.get("scale", "custom"), seed=int(d.get("seed", 0)),
                  config=d.get("config", {}))
    db.add(sc)
    db.flush()
    for r in d["resources"]:
        if r["base_id"] not in base_ids:
            raise HTTPException(422, f"Unknown base {r['base_id']} for unit {r['code']}")
        state = r.get("state", "available")
        db.add(Resource(scenario_id=sc.id, code=r["code"], rtype=r["rtype"], base_id=r["base_id"],
                        capabilities=r.get("capabilities", []), capacity=r.get("capacity", 1),
                        team_size=r.get("team_size", 0), state=state,
                        initial_state=r.get("initial_state", state),
                        cost_base=r.get("cost_base", 10), cost_per_km=r.get("cost_per_km", 1)))
    for inc in d["incidents"]:
        node = inc.get("node_id")
        if node is None or not (0 <= node < g.n_nodes):
            node = g.nearest_node(inc["lat"], inc["lon"])
        db.add(Incident(scenario_id=sc.id, code=inc["code"], category=inc["category"],
                        severity=inc.get("severity", 1), priority=inc["priority"],
                        lat=inc["lat"], lon=inc["lon"], node_id=node,
                        location_label=inc.get("location_label", ""),
                        reported_minute=inc.get("reported_minute", 0.0),
                        status=inc.get("status", "open"), requirements=inc["requirements"],
                        service_minutes=inc.get("service_minutes", 30.0),
                        notes=inc.get("notes", "")))
    for rc in d.get("road_conditions", []):
        db.add(RoadCondition(scenario_id=sc.id, kind=rc["kind"], edge_ids=rc.get("edge_ids", []),
                             factor=rc.get("factor", 1.0), center_lat=rc.get("center_lat"),
                             center_lon=rc.get("center_lon"), radius_m=rc.get("radius_m"),
                             label=rc.get("label", ""), active=rc.get("active", True)))
    log_event(db, sc.id, "scenario", f"Scenario created: {sc.name} ({len(d['incidents'])} "
                                     f"incidents, {len(d['resources'])} units)")
    db.commit()
    db.refresh(sc)
    return sc


def generate_scenario(db: Session, params: GenParams) -> Scenario:
    definition = generate(get_graph(), bases_as_dicts(db), params)
    return create_from_definition(db, definition)


def to_definition(db: Session, sc: Scenario) -> dict:
    return {
        "name": sc.name, "scale": sc.scale, "seed": sc.seed, "config": sc.config,
        "resources": [{"code": r.code, "rtype": r.rtype, "base_id": r.base_id,
                       "capabilities": r.capabilities, "capacity": r.capacity,
                       "team_size": r.team_size, "state": r.initial_state,
                       "cost_base": r.cost_base, "cost_per_km": r.cost_per_km}
                      for r in sorted(sc.resources, key=lambda x: x.code)],
        "incidents": [{"code": i.code, "category": i.category, "severity": i.severity,
                       "priority": i.priority, "lat": i.lat, "lon": i.lon, "node_id": i.node_id,
                       "location_label": i.location_label, "reported_minute": i.reported_minute,
                       "requirements": i.requirements, "service_minutes": i.service_minutes,
                       "notes": i.notes}
                      for i in sorted(sc.incidents, key=lambda x: x.code)],
        "road_conditions": [{"kind": c.kind, "edge_ids": c.edge_ids, "factor": c.factor,
                             "center_lat": c.center_lat, "center_lon": c.center_lon,
                             "radius_m": c.radius_m, "label": c.label, "active": c.active}
                            for c in sc.road_conditions],
    }


def _safe_name(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_")[:60] or "scenario"
    return f"{stem}.json"


def export_scenario(db: Session, scenario_id: int) -> str:
    sc = get_scenario(db, scenario_id)
    SCENARIO_DIR.mkdir(parents=True, exist_ok=True)
    fname = _safe_name(f"{sc.scale}_seed{sc.seed}_{sc.id}")
    with open(SCENARIO_DIR / fname, "w", encoding="utf-8") as fh:
        json.dump(to_definition(db, sc), fh, indent=1)
    return fname


def list_scenario_files() -> list[str]:
    if not SCENARIO_DIR.exists():
        return []
    return sorted(p.name for p in SCENARIO_DIR.glob("*.json"))


def load_scenario_file(db: Session, filename: str) -> Scenario:
    if filename not in list_scenario_files():  # also blocks path traversal
        raise HTTPException(404, f"Scenario file {filename!r} not found")
    with open(SCENARIO_DIR / filename, encoding="utf-8") as fh:
        d = json.load(fh)
    d["name"] = f"{d['name']} (loaded)"
    return create_from_definition(db, d)


def reset_scenario(db: Session, scenario_id: int) -> Scenario:
    """Restore every unit to its initial state, reopen incidents, drop runs (fresh experiments)."""
    sc = get_scenario(db, scenario_id)
    for r in sc.resources:
        r.state = r.initial_state
    for i in sc.incidents:
        i.status = "open"
    db.execute(delete(ExperimentRun).where(ExperimentRun.scenario_id == sc.id))
    log_event(db, sc.id, "scenario", "Scenario reset to its initial state")
    db.commit()
    db.refresh(sc)
    return sc


def delete_scenario(db: Session, scenario_id: int) -> None:
    db.delete(get_scenario(db, scenario_id))
    db.commit()


def road_conditions(sc: Scenario) -> RoadConditions:
    rc = RoadConditions()
    for c in sc.road_conditions:
        if not c.active:
            continue
        if c.kind == "closure":
            rc.closed_edges.update(c.edge_ids)
        elif c.kind == "waterlogging":
            for e in c.edge_ids:
                rc.edge_factor[e] = max(rc.edge_factor.get(e, 1.0), c.factor)
        elif c.kind == "congestion":
            if c.edge_ids:
                for e in c.edge_ids:
                    rc.edge_factor[e] = rc.edge_factor.get(e, 1.0) * c.factor
            else:
                rc.global_factor *= c.factor
    return rc


def summary(db: Session, scenario_id: int) -> dict:
    sc = get_scenario(db, scenario_id)
    inc = sc.incidents
    res = sc.resources
    by_pri_status: dict[str, Counter] = {}
    for i in inc:
        by_pri_status.setdefault(i.priority, Counter())[i.status] += 1
    by_type_state: dict[str, Counter] = {}
    for r in res:
        by_type_state.setdefault(r.rtype, Counter())[r.state] += 1
    latest = db.scalars(select(ExperimentRun).where(ExperimentRun.scenario_id == sc.id)
                        .order_by(ExperimentRun.id.desc()).limit(1)).first()
    events = db.scalars(select(EventLog).where(EventLog.scenario_id == sc.id)
                        .order_by(EventLog.id.desc()).limit(15)).all()
    return {
        **allocation_summary(db, sc),
        "scenario": scenario_brief(sc),
        "incidents_total": len(inc),
        "incidents_by_priority": {k: dict(v) for k, v in by_pri_status.items()},
        "incidents_by_category": dict(Counter(i.category for i in inc)),
        "incidents_by_status": dict(Counter(i.status for i in inc)),
        "resources_total": len(res),
        "resources_by_type": {k: dict(v) for k, v in by_type_state.items()},
        "road_conditions": dict(Counter(c.kind for c in sc.road_conditions)),
        # newest run of any kind (proposal, committed or comparison); kept for API compatibility
        "latest_run": run_brief(latest) if latest else None,
        "events": [{"ts": e.ts.isoformat(), "kind": e.kind, "message": e.message} for e in events],
    }


def allocation_summary(db: Session, sc: Scenario) -> dict:
    """Committed state (incident/resource tables) and the latest proposal, kept separate."""
    cruns = committed_runs(db, sc.id)
    active = [i for i in sc.incidents if i.status != "closed"]
    status = Counter(i.status for i in active)
    rows = committed_assignments(cruns)
    slots = allocation_counts(a for i in active for a in rows.get(i.code, []))
    committed = {
        "run_ids": [r.id for r in cruns],
        "latest_run": run_brief(cruns[-1]) if cruns else None,
        "incidents_active": len(active),
        "fully_allocated": status["allocated"],
        "partially_allocated": status["partial"],
        "unallocated": status["unallocated"],
        "open": status["open"],
        "awaiting_allocation": sum(status[s] for s in ALLOCATABLE_STATUSES),
        "slots_filled": slots["slots_filled"],
        "slots_total": slots["slots_total"],
        "units_committed": slots["units_used"],
    }
    prop = latest_proposal(db, sc.id, cruns[-1].id if cruns else None)
    proposal = None
    if prop is not None:
        issues = proposal_issues(sc, prop)
        proposal = {"run": run_brief(prop), **allocation_counts(prop.assignments),
                    "commit_ready": not issues, "issues": issues}
    return {"committed": committed, "proposal": proposal}


def scenario_brief(sc: Scenario) -> dict:
    return {"id": sc.id, "name": sc.name, "scale": sc.scale, "seed": sc.seed,
            "config": sc.config, "created_at": sc.created_at.isoformat(),
            "incident_count": len(sc.incidents), "resource_count": len(sc.resources)}


def run_brief(r: ExperimentRun) -> dict:
    return {"id": r.id, "algorithm": r.algorithm, "seed": r.seed, "batch_id": r.batch_id,
            "created_at": r.created_at.isoformat(), "feasible": r.feasible,
            "committed": r.committed, "metrics": r.metrics, "timings": r.timings,
            "solver_stats": r.solver_stats, "ac3": r.ac3, "violations": r.violations,
            "params": r.params}
