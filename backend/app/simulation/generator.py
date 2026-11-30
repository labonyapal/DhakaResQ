"""Reproducible scenario generation (all data SIMULATED; seeded ``random.Random``).

Everything is drawn from one RNG seeded with ``seed``, in a fixed order, so the same
(parameters, seed) always yields the same scenario. Incident locations are random vertices of
the real OSM graph (largest strongly connected component) inside central Dhaka.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from app.routing.graph import MAJOR_CLASSES, RoadGraph
from app.simulation.profiles import (
    default_priority, default_requirements, profiles, service_minutes, sim_config,
)

CENTRAL_BBOX = (23.705, 90.345, 23.885, 90.470)


@dataclass
class GenParams:
    scale: str = "small"
    seed: int = 42
    incident_count: int | None = None
    supply_level: str = "normal"  # scarce | normal | ample
    road_level: str = "light"  # none | light | heavy
    arrival_span_minutes: float | None = None
    budget: float | None = None
    name: str | None = None


def _weighted(rng: random.Random, mix: dict[str, float]) -> str:
    keys = sorted(mix)
    return rng.choices(keys, weights=[mix[k] for k in keys], k=1)[0]


def location_label(g: RoadGraph, node: int) -> str:
    for _, e in g.out_adj[node] + g.in_adj[node]:
        if g.edge_name[e]:
            return f"near {g.edge_name[e]}"
    return f"road node {g.osm_id[node]}"


def candidate_nodes(g: RoadGraph) -> list[int]:
    s, w, n, e = CENTRAL_BBOX
    return [i for i in range(g.n_nodes)
            if g.in_main_scc[i] and s <= g.lat[i] <= n and w <= g.lon[i] <= e]


def generate(g: RoadGraph, bases: list[dict], p: GenParams) -> dict:
    """Return a plain-dict scenario definition (same schema as data/scenarios/*.json)."""
    cfg = sim_config()
    scale_cfg = cfg["scales"][p.scale]
    rng = random.Random(p.seed)
    n_inc = p.incident_count or scale_cfg["incidents"]
    span = p.arrival_span_minutes if p.arrival_span_minutes is not None \
        else scale_cfg["arrival_span_minutes"]
    supply = cfg["supply_levels"][p.supply_level]
    caps = cfg["capability_rates"]
    costs = cfg["costs"]

    # ---- resources -----------------------------------------------------------------
    resources: list[dict] = []
    for b in sorted(bases, key=lambda x: x["id"]):
        if b["kind"] == "hospital":
            rtype, prefix, rng_range = "ambulance", "AMB", supply["ambulances_per_hospital"]
        elif b["kind"] == "fire_station":
            rtype, prefix, rng_range = "fire", "FIRE", supply["fire_units_per_station"]
        else:
            rtype, prefix, rng_range = "rescue", "RT", supply["teams_per_base"]
        for k in range(1, rng.randint(*rng_range) + 1):
            unit = {"code": f"{prefix}-{b['id']}-{k}", "rtype": rtype, "base_id": b["id"],
                    "capacity": 1, "team_size": 0,
                    "cost_base": costs[rtype]["base"], "cost_per_km": costs[rtype]["per_km"]}
            if rtype == "ambulance":
                unit["capabilities"] = ["BLS"] + (["ALS"] if rng.random() < caps["ambulance"]["ALS"] else [])
                unit["capacity"] = 2 if rng.random() < caps["ambulance_capacity_2_rate"] else 1
            elif rtype == "fire":
                unit["capabilities"] = ["pump"] + [c for c in ("ladder", "hazmat")
                                                   if rng.random() < caps["fire"][c]]
            else:
                unit["capabilities"] = ["general"] + [c for c in ("confined_space", "water_rescue",
                                                                  "collapse_search")
                                                      if rng.random() < caps["rescue"][c]]
                unit["team_size"] = 10 if rng.random() < caps["rescue_team_size_10_rate"] else 5
            unit["state"] = "unavailable" if rng.random() < supply["unavailable_fraction"] else "available"
            resources.append(unit)

    # ---- incidents -------------------------------------------------------------------
    nodes = candidate_nodes(g)
    incidents: list[dict] = []
    for i in range(1, n_inc + 1):
        cat = _weighted(rng, cfg["category_mix"])
        sev = int(_weighted(rng, cfg["severity_mix"]))
        node = rng.choice(nodes)
        t = round(rng.uniform(0, span), 1) if span > 0 else 0.0
        incidents.append({
            "code": f"INC-{i:04d}", "category": cat, "severity": sev,
            "priority": default_priority(cat, sev), "lat": g.lat[node], "lon": g.lon[node],
            "node_id": node, "location_label": location_label(g, node), "reported_minute": t,
            "requirements": default_requirements(cat, sev),
            "service_minutes": service_minutes(cat),
            "notes": f"Simulated {profiles()[cat]['label'].lower()} (severity {sev}).",
        })
    incidents.sort(key=lambda x: x["reported_minute"])
    for i, inc in enumerate(incidents, 1):
        inc["code"] = f"INC-{i:04d}"

    # ---- road conditions (simulated; OSM provides geometry only) -----------------------
    rc_cfg = cfg["road_condition_levels"][p.road_level]
    conditions: list[dict] = []
    major = [e for e in range(g.n_edges) if g.classes[g.edge_cls[e]] in MAJOR_CLASSES]
    for e in rng.sample(major, rc_cfg["closures"]):
        conditions.append({"kind": "closure", "edge_ids": [e], "factor": 1.0,
                           "label": f"Simulated closure: {g.edge_name[e] or 'unnamed road'}"})
    for _ in range(rc_cfg["waterlog_zones"]):
        node = rng.choice(nodes)
        radius = rng.randint(300, 700)
        conditions.append(_waterlog(g, node, radius, 3.0, "Simulated waterlogging zone"))
    for inc in incidents:
        impact = profiles()[inc["category"]].get("road_impact", {})
        if "waterlog_radius_m" in impact and inc["severity"] >= 2:
            conditions.append(_waterlog(g, inc["node_id"], impact["waterlog_radius_m"],
                                        impact["slowdown_factor"],
                                        f"Waterlogging around {inc['code']}"))
        if "closure_radius_m" in impact:
            near = [e for e in g.edges_near(inc["lat"], inc["lon"], impact["closure_radius_m"])
                    if inc["node_id"] not in (g.edge_u[e], g.edge_v[e])]
            for e in rng.sample(near, min(3, len(near))):
                conditions.append({"kind": "closure", "edge_ids": [e], "factor": 1.0,
                                   "label": f"Debris closure near {inc['code']}"})
    if rc_cfg["congestion_factor"] != 1.0:
        conditions.append({"kind": "congestion", "edge_ids": [],
                           "factor": rc_cfg["congestion_factor"],
                           "label": "Simulated citywide congestion multiplier"})

    name = p.name or f"{p.scale.title()} · {p.supply_level} supply · {p.road_level} roads · seed {p.seed}"
    return {
        "name": name, "scale": p.scale, "seed": p.seed,
        "config": {"supply_level": p.supply_level, "road_level": p.road_level,
                   "arrival_span_minutes": span, "budget": p.budget,
                   "incident_count": n_inc,
                   "response_windows_minutes": cfg["response_windows_minutes"],
                   "turnout_minutes": cfg["turnout_minutes"], "max_domain": cfg["max_domain"],
                   "joint_rescue": cfg["joint_rescue"], "simulated": True},
        "resources": resources, "incidents": incidents, "road_conditions": conditions,
    }


def _waterlog(g: RoadGraph, node: int, radius: float, factor: float, label: str) -> dict:
    lat, lon = g.lat[node], g.lon[node]
    return {"kind": "waterlogging", "edge_ids": g.edges_near(lat, lon, radius), "factor": factor,
            "center_lat": lat, "center_lon": lon, "radius_m": radius, "label": label}
