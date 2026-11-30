"""Route estimation, alternates, blocked-route detection and per-incident candidate feasibility."""

from __future__ import annotations

from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.csp.builder import unit_unary_reason
from app.csp.model import BuildConfig, IncidentSpec, Unit
from app.models.entities import Incident
from app.routing.conditions import INF, NO_CONDITIONS
from app.routing.dijkstra import Path, alternate_path, shortest_path, sssp
from app.routing.graph import CLASS_SPEED_KMH, MAJOR_CLASSES, get_graph
from app.services.scenario_service import get_scenario, road_conditions
from app.simulation.profiles import expand_requirements, sim_config


def _path_json(p: Path | None, g, label: str) -> dict | None:
    if p is None:
        return None
    return {"label": label, "minutes": round(p.minutes, 2), "km": round(p.km, 3),
            "edges": len(p.edges), "coords": [[round(a, 6), round(b, 6)] for a, b in p.coords(g)]}


def route(db: Session, scenario_id: int, from_node: int, to_node: int) -> dict:
    g = get_graph()
    sc = get_scenario(db, scenario_id)
    rc = road_conditions(sc)
    costs = rc.edge_costs(g)
    best = shortest_path(g, from_node, to_node, costs)
    nominal = shortest_path(g, from_node, to_node, NO_CONDITIONS.edge_costs(g))
    blocked_edges = [e for e in (nominal.edges if nominal else []) if e in rc.closed_edges]
    alt = alternate_path(g, from_node, to_node, costs, best) if best else None
    return {
        "reachable": best is not None,
        "selected": _path_json(best, g, "Selected route (current simulated conditions)"),
        "alternate": _path_json(alt, g, "Alternate route"),
        "nominal": _path_json(nominal, g, "Free-flow shortest route (no simulated conditions)"),
        "nominal_blocked": bool(blocked_edges),
        "blocked_edges_on_nominal": len(blocked_edges),
        "note": "SIMULATED travel times: OSM geometry + modelled speeds and scenario conditions.",
    }


def route_for_unit(db: Session, scenario_id: int, unit_code: str, incident_code: str) -> dict:
    sc = get_scenario(db, scenario_id)
    unit = next((r for r in sc.resources if r.code == unit_code), None)
    inc = next((i for i in sc.incidents if i.code == incident_code), None)
    if unit is None or inc is None:
        raise HTTPException(404, "Unit or incident not found in scenario")
    out = route(db, scenario_id, unit.base.node_id, inc.node_id)
    out.update({"unit": unit_code, "incident": incident_code, "base": unit.base_id,
                "base_name": unit.base.name})
    return out


def candidates(db: Session, scenario_id: int, incident_id: int) -> dict:
    """Per required slot: every unit of the right type with its feasibility verdict."""
    inc = db.get(Incident, incident_id)
    if inc is None or inc.scenario_id != scenario_id:
        raise HTTPException(404, "Incident not found")
    sc = get_scenario(db, scenario_id)
    cfg = {**sim_config(), **(sc.config or {})}
    window = cfg["response_windows_minutes"][inc.priority]
    # Exact base→incident times for every base via one reverse Dijkstra from the incident
    # (identical to the forward searches used by the allocation travel table).
    g = get_graph()
    costs = road_conditions(sc).edge_costs(g)
    to_inc, to_inc_km = sssp(g, inc.node_id, costs, reverse=True)
    spec = IncidentSpec(inc.code, inc.category, inc.priority, inc.reported_minute, inc.node_id,
                        inc.service_minutes, window, expand_requirements(inc.requirements))
    bcfg = BuildConfig(turnout_minutes=cfg["turnout_minutes"])

    def travel(base_node: int):
        m = to_inc[base_node]
        return None if m == INF else (m, to_inc_km[base_node])

    slots_out = []
    for k, req in enumerate(spec.slots):
        rows = []
        for r in sorted(sc.resources, key=lambda x: x.code):
            if r.rtype != req.rtype:
                continue
            u = Unit(r.code, r.rtype, r.base_id, frozenset(r.capabilities), r.capacity,
                     r.team_size, r.state, r.cost_base, r.cost_per_km)
            tr = travel(r.base.node_id)
            reason = unit_unary_reason(u, req, spec, tr, bcfg)
            if reason == "capacity" and req.rtype == "rescue":
                pair_reason = unit_unary_reason(u, req, spec, tr, bcfg, for_pair=True)
                reason = None if pair_reason is None else pair_reason
                joint = pair_reason is None
            else:
                joint = False
            rows.append({"unit": r.code, "base": r.base_id, "base_name": r.base.name,
                         "state": r.state, "capabilities": r.capabilities,
                         "team_size": r.team_size, "capacity": r.capacity,
                         "travel_minutes": round(tr[0] + bcfg.turnout_minutes, 2) if tr else None,
                         "distance_km": round(tr[1], 3) if tr else None,
                         "feasible": reason is None, "joint_only": joint, "reason": reason})
        rows.sort(key=lambda x: (not x["feasible"], x["travel_minutes"] or 1e9))
        slots_out.append({"k": k, "type": req.rtype, "capabilities": sorted(req.capabilities),
                          "persons": req.persons, "min_capacity": req.min_capacity,
                          "candidates": rows,
                          "feasible_count": sum(1 for x in rows if x["feasible"])})
    return {"incident": inc.code, "priority": inc.priority, "window_minutes": window,
            "slots": slots_out}


@lru_cache(maxsize=4)
def roads_geojson(min_level: str = "major") -> dict:
    """Road layer for the map, built from the same OSM graph used for routing."""
    g = get_graph()
    keep = MAJOR_CLASSES if min_level == "major" else MAJOR_CLASSES | {"tertiary", "tertiary_link"}
    feats = []
    for e in range(g.n_edges):
        cls = g.classes[g.edge_cls[e]]
        if cls in keep:
            feats.append({"type": "Feature", "properties": {"e": e, "c": cls},
                          "geometry": {"type": "LineString", "coordinates":
                                       [[round(lo, 5), round(la, 5)] for la, lo in g.edge_coords(e)]}})
    return {"type": "FeatureCollection", "features": feats}


def conditions_geojson(db: Session, scenario_id: int) -> dict:
    g = get_graph()
    sc = get_scenario(db, scenario_id)
    feats = []
    for c in sc.road_conditions:
        if c.kind == "congestion" and not c.edge_ids:
            continue
        for e in c.edge_ids[:400]:
            feats.append({"type": "Feature",
                          "properties": {"kind": c.kind, "label": c.label, "factor": c.factor,
                                         "condition_id": c.id, "active": c.active},
                          "geometry": {"type": "LineString", "coordinates":
                                       [[round(lo, 5), round(la, 5)] for la, lo in g.edge_coords(e)]}})
    zones = [{"id": c.id, "kind": c.kind, "label": c.label, "lat": c.center_lat,
              "lon": c.center_lon, "radius_m": c.radius_m, "factor": c.factor, "active": c.active}
             for c in sc.road_conditions if c.center_lat is not None]
    global_factor = road_conditions(sc).global_factor
    return {"edges": {"type": "FeatureCollection", "features": feats}, "zones": zones,
            "global_congestion_factor": global_factor}


def network_meta() -> dict:
    g = get_graph()
    return {**g.meta, "routing_vertices": g.n_nodes, "routing_edges": g.n_edges,
            "main_scc_vertices": g.main_scc_size,
            "speed_model_kmh": CLASS_SPEED_KMH}

