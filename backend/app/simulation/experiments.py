"""Batch experiment runner → docs/results (JSON, Markdown tables, SVG charts).

    python -m app.simulation.experiments                 # full suite (≈10 min)
    python -m app.simulation.experiments --quick         # small/medium only, 2 seeds

Every number written comes from actual runs persisted in the configured database.
Each scenario is generated from a fixed seed. Every algorithm then runs on the same routing
table and the same AC-3-reduced domains, once per solver seed, with identical limits.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.database.init_db import init_db
from app.database.session import SessionLocal
from app.services import allocation_service as al
from app.services import scenario_service as ss
from app.simulation.generator import GenParams

SUITE = [
    # (label, params) – feasible and deliberately over-subscribed cases at every scale
    ("small-ample", GenParams(scale="small", seed=101, supply_level="ample", road_level="light")),
    ("small-scarce", GenParams(scale="small", seed=102, supply_level="scarce", road_level="heavy")),
    ("medium-ample", GenParams(scale="medium", seed=201, supply_level="ample", road_level="light")),
    ("medium-scarce", GenParams(scale="medium", seed=202, supply_level="scarce", road_level="heavy")),
    ("large-normal", GenParams(scale="large", seed=301, supply_level="normal", road_level="light")),
    ("large-scarce", GenParams(scale="large", seed=302, supply_level="scarce", road_level="heavy")),
]
ALG_COLOR = {"backtracking": "#2a78d6", "cbj": "#eb6834", "min_conflicts": "#1baf7a"}  # light-mode slots 1-3
ALG_SHORT = {"backtracking": "BT", "cbj": "CBJ", "min_conflicts": "MC"}


def run_suite(quick: bool, out_dir: Path, time_limit: float) -> dict:
    init_db()
    db = SessionLocal()
    seeds = [1, 2] if quick else [1, 2, 3]
    suite = SUITE[:4] if quick else SUITE
    limits = al.default_limits(time_limit_s=time_limit)
    results = []
    for label, params in suite:
        params.name = f"EXP {label} seed {params.seed}"
        sc = ss.generate_scenario(db, params)
        ctx = al.build_context(db, sc.id)
        ac3_rep = al.run_ac3(db, sc.id)
        cmp_ = al.compare(db, sc.id, seeds, limits)
        n_units = len(sc.resources)
        results.append({
            "label": label, "scenario_id": sc.id, "params": params.__dict__,
            "incidents": len(sc.incidents), "units": n_units,
            "units_available": ctx.units_available, "variables": ctx.problem.n,
            "routing_ms": round(ctx.routing_ms, 1), "ac3": ac3_rep["summary"],
            "ac3_wipeouts": len(ac3_rep["wipeouts"]), "unary_wipeouts": len(ac3_rep["unary_wipeouts"]),
            "batch_id": cmp_["batch_id"], "aggregate": cmp_["aggregate"],
            "runs": [{k: r[k] for k in ("id", "algorithm", "seed", "feasible", "timings",
                                         "solver_stats", "metrics", "violations")}
                     for r in cmp_["runs"]],
        })
        logging.info("%s done (batch %s)", label, cmp_["batch_id"])
    env = al.environment()
    doc = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "environment": env, "database": SessionLocal.kw["bind"].url.get_backend_name(),
           "limits": limits.__dict__ | {"solver_seeds": seeds}, "scenarios": results}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "experiments.json").write_text(json.dumps(doc, indent=1), encoding="utf-8")
    (out_dir / "results.md").write_text(markdown(doc), encoding="utf-8")
    for key, title, unit in [("solver_ms", "Solver time", "ms"),
                             ("incidents_fully_served_pct", "Incidents fully served", "%"),
                             ("slots_unmet", "Unmet resource slots", "slots"),
                             ("nodes", "Search effort (nodes / MC iterations)", "count"),
                             ("avg_travel_minutes", "Average simulated travel", "min")]:
        (out_dir / f"chart_{key}.svg").write_text(svg_chart(doc, key, title, unit), encoding="utf-8")
    return doc


def _m(agg: dict, alg: str, key: str, d: int = 1) -> str:
    s = agg.get(alg, {}).get(key)
    if not isinstance(s, dict):
        return "—"
    return f"{s['mean']:.{d}f} ± {s['std']:.{d}f}" if s["std"] else f"{s['mean']:.{d}f}"


def markdown(doc: dict) -> str:
    L = [f"# Experimental results (generated {doc['generated_at']})", "",
         f"Environment: Python {doc['environment']['python']} · {doc['environment']['platform']} · "
         f"{doc['environment']['processor']} · {doc['environment']['cpu_count']} logical CPUs · "
         f"database: {doc['database']}", "",
         f"Limits (identical for all algorithms): {doc['limits']['time_limit_s']} s time limit, "
         f"{doc['limits']['node_limit']:,} nodes (BT/CBJ), {doc['limits']['max_iterations']:,} "
         f"iterations and {doc['limits']['max_restarts']} restarts (MC); solver seeds "
         f"{doc['limits']['solver_seeds']}. Values are mean ± population SD over the seeds.", "",
         "## Scenarios and AC-3", "",
         "| Scenario | Incidents | Units (avail.) | Variables | Routing | AC-3 arcs | Values removed | "
         "Mean domain before→after | AC-3 wipeouts | Unary wipeouts | AC-3 time |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in doc["scenarios"]:
        a = s["ac3"]
        L.append(f"| {s['label']} | {s['incidents']} | {s['units']} ({s['units_available']}) | "
                 f"{s['variables']} | {s['routing_ms'] / 1000:.1f} s | {a['arcs_initial']:,} | "
                 f"{a['values_removed']} | {a['domain_mean_before']} → {a['domain_mean_after']} | "
                 f"{s['ac3_wipeouts']} | {s['unary_wipeouts']} | {a['time_ms']:.1f} ms |")
    rows = [("Solver time (ms)", "solver_ms", 1), ("Nodes / iterations", "nodes", 0),
            ("Constraint checks", "constraint_checks", 0), ("Backtracks", "backtracks", 0),
            ("Backjumps", "backjumps", 0), ("Restarts", "restarts", 1),
            ("Best conflict score", "best_conflict_score", 1),
            ("Feasibility rate", "feasibility_rate", 2),
            ("Incidents fully served", "incidents_fully_served", 1),
            ("Fully served %", "incidents_fully_served_pct", 1),
            ("Super-emergency served", "served_super_emergency", 1),
            ("Emergency served", "served_emergency", 1),
            ("Slots filled %", "slots_filled_pct", 1), ("Unmet slots", "slots_unmet", 1),
            ("Unmet weight (objective)", "unmet_weight", 0),
            ("Avg travel (min)", "avg_travel_minutes", 2), ("Total route km", "total_route_km", 1),
            ("Modelled cost", "total_cost", 0), ("Utilisation %", "utilization_pct", 1),
            ("End-to-end time (ms)", "total_ms", 0)]
    for s in doc["scenarios"]:
        agg = s["aggregate"]
        L += ["", f"## {s['label']} ({s['incidents']} incidents, {s['variables']} slot variables, "
                  f"batch `{s['batch_id']}`)", "",
              "| Metric | Backtracking | CBJ | Min-Conflicts |", "|---|---|---|---|"]
        for label, key, d in rows:
            L.append(f"| {label} | " + " | ".join(_m(agg, a, key, d) for a in
                                                 ("backtracking", "cbj", "min_conflicts")) + " |")
        feas = " · ".join(f"{ALG_SHORT[a]} {agg[a]['feasible_runs']}/{agg[a]['runs']} validated, "
                          f"{agg[a]['violations_total']} violations" for a in agg)
        L.append(f"\nValidation: {feas}.")
        opt = {a: sum(1 for r in s["runs"] if r["algorithm"] == a and r["solver_stats"].get("proved_optimal"))
               for a in ("backtracking", "cbj")}
        L.append(f"Search completed (proved optimal) within limits: BT {opt['backtracking']}, CBJ {opt['cbj']} runs.")
    return "\n".join(L) + "\n"


def svg_chart(doc: dict, key: str, title: str, unit: str) -> str:
    """Grouped bars: one group per scenario, one bar per algorithm, whiskers = ±1 SD."""
    scen = doc["scenarios"]
    algs = ["backtracking", "cbj", "min_conflicts"]
    vals = [[(s["aggregate"].get(a, {}).get(key) or {"mean": 0, "std": 0}) for a in algs] for s in scen]
    vmax = max([v["mean"] + v["std"] for g in vals for v in g] + [1e-9]) * 1.12
    W, H, left, top, bottom = 860, 340, 64, 48, 64
    pw, ph = W - left - 20, H - top - bottom
    gw = pw / len(scen)
    bw = min(26, (gw - 24) / 3)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="Inter,Segoe UI,sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           f'<text x="{left}" y="22" font-size="15" font-weight="600" fill="#1d1d1b">{title}</text>',
           f'<text x="{left}" y="38" font-size="11" fill="#6b6a64">mean ± 1 SD over solver seeds · unit: {unit}</text>']
    for t in range(5):
        v = vmax * t / 4
        y = top + ph - ph * t / 4
        out.append(f'<line x1="{left}" x2="{W - 20}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e6e5e0"/>')
        out.append(f'<text x="{left - 6}" y="{y + 4:.1f}" font-size="10" text-anchor="end" fill="#6b6a64">{v:,.{0 if vmax > 20 else 1}f}</text>')
    for gi, s in enumerate(scen):
        gx = left + gi * gw + (gw - 3 * bw - 4) / 2
        for ai, a in enumerate(algs):
            v = vals[gi][ai]
            h = ph * v["mean"] / vmax
            x = gx + ai * (bw + 2)
            y = top + ph - h
            out.append(f'<path d="M{x:.1f},{top + ph:.1f} V{y + min(4, h):.1f} q0,-4 4,-4 h{bw - 8:.1f} q4,0 4,4 V{top + ph:.1f} Z" fill="{ALG_COLOR[a]}"><title>{ALG_SHORT[a]} · {s["label"]}: {v["mean"]:.2f} ± {v["std"]:.2f}</title></path>' if h > 4 else
                       f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(h, 0.5):.1f}" fill="{ALG_COLOR[a]}"/>')
            if v["std"]:
                y1, y2 = top + ph - ph * (v["mean"] + v["std"]) / vmax, top + ph - ph * max(0, v["mean"] - v["std"]) / vmax
                cxm = x + bw / 2
                out.append(f'<path d="M{cxm:.1f},{y1:.1f} V{y2:.1f} M{cxm - 3:.1f},{y1:.1f} h6 M{cxm - 3:.1f},{y2:.1f} h6" stroke="#1d1d1b" stroke-width="1"/>')
        out.append(f'<text x="{left + gi * gw + gw / 2:.1f}" y="{top + ph + 18}" font-size="11" text-anchor="middle" fill="#1d1d1b">{s["label"]}</text>')
        out.append(f'<text x="{left + gi * gw + gw / 2:.1f}" y="{top + ph + 32}" font-size="10" text-anchor="middle" fill="#6b6a64">{s["incidents"]} inc · {s["variables"]} vars</text>')
    lx = left
    for a in algs:
        out.append(f'<rect x="{lx}" y="{H - 16}" width="10" height="10" rx="2" fill="{ALG_COLOR[a]}"/>'
                   f'<text x="{lx + 14}" y="{H - 7}" font-size="11" fill="#1d1d1b">{ {"backtracking": "Backtracking (FC)", "cbj": "CBJ", "min_conflicts": "Min-Conflicts"}[a]}</text>')
        lx += 150
    out.append(f'<line x1="{left}" x2="{W - 20}" y1="{top + ph}" y2="{top + ph}" stroke="#9c9a92"/></svg>')
    return "\n".join(out)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--time-limit", type=float, default=settings.solver_time_limit_s)
    ap.add_argument("--out", type=Path, default=settings.data_dir.parent / "docs" / "results")
    args = ap.parse_args()
    doc = run_suite(args.quick, args.out, args.time_limit)
    print(markdown(doc))


if __name__ == "__main__":
    main()
