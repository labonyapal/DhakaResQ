"""Assignment 3 service layer (adversarial emergency routing).

Kept separate from every Assignment 2 service: it only *reads* the shared OSM road graph and
stores its live runs in its own ``a3_runs`` table. Nothing here is loaded until an Assignment 3
endpoint is called (``status()`` reports what has been activated).
"""

from __future__ import annotations

import json
import math
import statistics
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import session as dbs
from app.disruption.actions import ACTION_INFO, DisruptionParams
from app.disruption.policies import POLICIES
from app.disruption.scenarios import SCENARIOS
from app.experiments.episode import build_game, run_episode
from app.graph import game_graph as ggm
from app.graph.game_graph import GameGraph
from app.graph.objective import Weights
from app.graph.road_state import PROFILES
from app.models.adversarial import AdversarialRun
from app.schemas.adversarial import DecisionRequest, EpisodeRequest, GameIn
from app.search.engine import ALGORITHM_LABEL, ALGORITHMS, SearchConfig, run_search
from app.search.game import GameConfig
from app.search.trace import TreeTrace

RESULTS_FILE = ggm.BENCHMARK_DIR / "results" / "a3_benchmarks.json"
_table_ready = False


# ---------------------------------------------------------------------- helpers
def clean(o):
    """JSON-safe copy: non-finite floats become None (never silently shown as numbers)."""
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def _ensure_table() -> None:
    global _table_ready
    if not _table_ready:
        AdversarialRun.__table__.create(bind=dbs.engine, checkfirst=True)
        _table_ready = True


def graph(name: str) -> GameGraph:
    try:
        return ggm.load_game_graph(name)
    except KeyError:
        raise HTTPException(404, f"Unknown graph {name!r}. Run the benchmark generator "
                                 "(python -m app.experiments.benchmark) to create subsets.")


def default_leg(gg: GameGraph, s: int, t: int) -> float:
    if gg.kind == "full":
        return 600.0
    return float(max(150, min(800, round(gg.dist_m(s, t) / 8 / 50) * 50)))


def endpoints(gg: GameGraph, req: GameIn) -> tuple[int, int]:
    s = gg.nearest(req.source.lat, req.source.lon) if req.source else gg.source
    t = gg.nearest(req.target.lat, req.target.lon) if req.target else gg.target
    if s == t:
        raise HTTPException(422, "Source and destination snap to the same intersection.")
    return s, t


def configs(gg: GameGraph, req: GameIn, s: int, t: int) -> tuple[GameConfig, Weights]:
    gcfg = GameConfig(max_branch=req.max_branch, n_targets=req.n_targets,
                      disruption_budget=req.disruption_budget,
                      leg_m=req.leg_m or default_leg(gg, s, t))
    return gcfg, Weights(**req.weights.model_dump())


def _store(db: Session, kind: str, gname: str, scenario: str, algorithm: str, seed: int,
           runtime_ms: float, config: dict, summary: dict, result: dict) -> int:
    _ensure_table()
    run = AdversarialRun(kind=kind, source="live", graph=gname, scenario=scenario,
                         algorithm=algorithm, seed=seed, runtime_ms=runtime_ms,
                         config=clean(config), summary=clean(summary), result=clean(result))
    db.add(run)
    db.commit()
    return run.id


# ---------------------------------------------------------------------- meta
def status() -> dict:
    return {"assignment": 3, "title": "Adversarial Emergency Routing", "optional_mode": True,
            "loaded_graphs": ggm.loaded_graph_names(),
            "precomputed_benchmarks_available": RESULTS_FILE.exists()}


def meta() -> dict:
    return clean({
        "graphs": ggm.available_graphs(),
        "scenarios": [s.as_dict() for s in SCENARIOS.values()],
        "profiles": {k: p.label for k, p in PROFILES.items()},
        "algorithms": [{"key": a, "label": ALGORITHM_LABEL[a]} for a in ALGORITHMS],
        "policies": list(POLICIES),
        "actions": ACTION_INFO,
        "weights": Weights().as_dict(),
        "game_defaults": GameConfig().as_dict(),
        "disruption_params": DisruptionParams().as_dict(),
        "attributes": {
            "congestion": "0-100, higher = worse traffic",
            "waterlogging": "0-100, higher = worse waterlogging",
            "damage": "0-100, higher = worse road condition",
            "safety": "0-100, higher = SAFER road",
            "blocked": "closed segment, never traversable",
        },
        "data_notice": ("Road geometry: OpenStreetMap contributors (ODbL). Congestion, "
                        "waterlogging, damage, safety and blockages are SIMULATED - OSM provides "
                        "no live traffic or road-condition data."),
    })


def snap(gname: str, lat: float, lon: float) -> dict:
    gg = graph(gname)
    i = gg.nearest(lat, lon)
    return {"node": i, "lat": gg.lat[i], "lon": gg.lon[i],
            "distance_m": round(math.hypot((gg.lat[i] - lat) * 111_320,
                                           (gg.lon[i] - lon) * 111_320 * math.cos(math.radians(lat))), 1)}


def roads(gname: str, scenario: str, seed: int, source: tuple[float, float] | None,
          target: tuple[float, float] | None, limit: int = 9000) -> dict:
    """Road segments for the map with their simulated initial (ACTUAL = REPORTED) attributes.
    Subsets are returned whole; for the full graph only the operating area around the source
    and destination is returned (it is still the full graph that is searched)."""
    if scenario not in SCENARIOS:
        raise HTTPException(422, "unknown scenario")
    gg = graph(gname)
    s = gg.nearest(*source) if source else gg.source
    t = gg.nearest(*target) if target else gg.target
    game = build_game(gg, SCENARIOS[scenario], seed, Weights(), GameConfig(), s, t)
    base = game.base
    edges = range(gg.n_edges)
    clipped = False
    if gg.n_edges > limit:
        m = max(900.0, 0.45 * gg.dist_m(s, t))
        x0, x1 = min(gg.x[s], gg.x[t]) - m, max(gg.x[s], gg.x[t]) + m
        y0, y1 = min(gg.y[s], gg.y[t]) - m, max(gg.y[s], gg.y[t]) + m
        inside = [e for e in edges
                  if x0 <= (gg.x[gg.eu[e]] + gg.x[gg.ev[e]]) / 2 <= x1
                  and y0 <= (gg.y[gg.eu[e]] + gg.y[gg.ev[e]]) / 2 <= y1]
        if len(inside) > limit:  # keep the more important roads first
            inside.sort(key=lambda e: (gg.ecls[e] in ("service", "living_street", "residential"),
                                       -gg.elen[e]))
            inside = inside[:limit]
        edges, clipped = inside, True
    out = []
    for e in edges:
        out.append({"id": e, "coords": gg.edge_coords(e), "cls": gg.ecls[e],
                    "name": gg.ename[e], "len": round(gg.elen[e], 1), "oneway": gg.oneway[e],
                    "c": base.c[e], "w": base.w[e], "d": base.d[e], "s": base.s[e]})
    return {"graph": gg.info(), "scenario": scenario, "seed": seed, "profile": base.profile,
            "source": s, "target": t, "source_latlon": [gg.lat[s], gg.lon[s]],
            "target_latlon": [gg.lat[t], gg.lon[t]], "leg_m_default": default_leg(gg, s, t),
            "edges": out, "clipped_to_operating_area": clipped,
            "edges_total": gg.n_edges, "simulated": True}


# ---------------------------------------------------------------------- live experiments
def episode(db: Session, req: EpisodeRequest) -> dict:
    gg = graph(req.graph)
    s, t = endpoints(gg, req)
    gcfg, W = configs(gg, req, s, t)
    scfg = SearchConfig(depth=req.depth, rollouts=req.rollouts, uct_c=req.uct_c,
                        time_limit_s=req.time_limit_s)
    out = run_episode(gg, req.scenario, req.algorithm, scfg, gcfg, W, req.policy, req.seed,
                      s, t, with_baseline=req.with_baseline)
    out["result_source"] = "live"
    summary = {"termination": out["termination"], **{k: out["final_route"][k] for k in (
        "actual_cost", "estimated_cost", "estimation_gap", "km")},
        "reroutes": out["reroutes"], "disruptions": out["disruptions"],
        "decisions": out["totals"]["decisions"], "nodes_visited": out["totals"]["nodes_visited"],
        "cost_increase_pct": (out.get("comparison") or {}).get("cost_increase_pct")}
    out = clean(out)
    out["run_id"] = _store(db, "episode", req.graph, req.scenario, req.algorithm, req.seed,
                           out["totals"]["runtime_ms"], req.model_dump(), summary, out)
    return out


def _sd(xs: list[float]) -> float:
    return statistics.stdev(xs) if len(xs) > 1 else 0.0


def _traced(alg: str, game, root, cfg: SearchConfig, measured, seed: int = 0) -> dict:
    """Re-run an already measured search with a tree recorder, for the Search-tree view only.

    The measured numbers come from the untraced run. This replay uses the same game, seed and
    configuration (graph-search caches are warm, so it is fast) and must select the same action
    with the same value; ``consistent`` reports that check."""
    tr = TreeTrace()
    r = run_search(alg, game, root, cfg, seed=seed, tracer=tr)
    same_action = (r.action.key if r.action else None) == (measured.action.key if measured.action else None)
    same_value = (r.value == measured.value) or (
        math.isfinite(r.value) and math.isfinite(measured.value) and abs(r.value - measured.value) <= 1e-9)
    return {**tr.as_dict(), "consistent": bool(same_action and same_value)}


def decision(db: Session, req: DecisionRequest) -> dict:
    """One decision from the initial state, every algorithm on the SAME game, depth, action
    order and evaluation function; graph-search caches are cleared before every run."""
    gg = graph(req.graph)
    s, t = endpoints(gg, req)
    gcfg, W = configs(gg, req, s, t)
    game = build_game(gg, SCENARIOS[req.scenario], req.seed, W, gcfg, s, t)
    root = game.coordinator_view(game.initial_state())
    options = game.legal_actions(root)
    out: dict = {
        "result_source": "live", "graph": gg.info(), "scenario": SCENARIOS[req.scenario].as_dict(),
        "seed": req.seed, "depth": req.depth, "game_config": gcfg.as_dict(),
        "weights": W.as_dict(), "source": s, "target": t,
        "source_latlon": [gg.lat[s], gg.lon[s]], "target_latlon": [gg.lat[t], gg.lon[t]],
        "root_options": [{"action": a.key, "kind": a.kind, "estimated_cost": a.est_cost,
                          "coords": gg.path_coords(s, a.route_edges)} for a in options],
        "results": {}, "mcts": [], "mcts_summary": [],
    }
    for alg in ("minimax", "alphabeta"):
        if alg not in req.algorithms:
            continue
        game.clear_cache()
        r = run_search(alg, game, root, SearchConfig(depth=req.depth, time_limit_s=req.time_limit_s))
        out["results"][alg] = {
            "label": ALGORITHM_LABEL[alg], "completed": r.completed, "note": r.note,
            "action": r.action.key if r.action else None,
            "kind": r.action.kind if r.action else None, "value": r.value,
            "stats": r.stats.as_dict(), "root": r.root,
            "route_coords": gg.path_coords(s, r.action.route_edges) if r.action else None,
        }
        if r.completed:
            out["results"][alg]["trace"] = _traced(
                alg, game, root, SearchConfig(depth=req.depth, time_limit_s=req.time_limit_s), r)
    mm, ab = out["results"].get("minimax"), out["results"].get("alphabeta")
    if mm and ab and mm["completed"] and ab["completed"]:
        v1, v2 = mm["stats"]["nodes_visited"], ab["stats"]["nodes_visited"]
        out["checks"] = {
            "same_value": abs(mm["value"] - ab["value"]) <= 1e-9,
            "same_action": mm["action"] == ab["action"],
            "node_reduction_pct": round(100 * (v1 - v2) / v1, 2) if v1 else None,
            "expanded_reduction_pct": round(100 * (mm["stats"]["nodes_expanded"]
                                                   - ab["stats"]["nodes_expanded"])
                                            / max(1, mm["stats"]["nodes_expanded"]), 2),
        }
    if "mcts" in req.algorithms:
        ref = mm["action"] if mm and mm["completed"] else (ab["action"] if ab else None)
        for b in req.mcts_budgets:
            rows = []
            for sd in req.mcts_seeds:
                game.clear_cache()
                r = run_search("mcts", game, root, SearchConfig(
                    depth=req.depth, rollouts=b, uct_c=req.uct_c, time_limit_s=req.time_limit_s),
                    seed=sd)
                row = {"budget": b, "seed": sd, "completed": r.completed, "note": r.note,
                       "action": r.action.key if r.action else None,
                       "kind": r.action.kind if r.action else None, "value": r.value,
                       "stats": r.stats.as_dict(), "root": r.root,
                       "route_coords": gg.path_coords(s, r.action.route_edges) if r.action else None}
                if sd == req.mcts_seeds[0] and r.completed:
                    row["trace"] = _traced("mcts", game, root, SearchConfig(
                        depth=req.depth, rollouts=b, uct_c=req.uct_c, time_limit_s=req.time_limit_s),
                        r, seed=sd)
                rows.append(row)
                out["mcts"].append(row)
            acts = Counter(r["action"] for r in rows)
            modal, cnt = acts.most_common(1)[0]
            vals = [r["value"] for r in rows if r["value"] is not None and math.isfinite(r["value"])]
            rts = [r["stats"]["runtime_ms"] for r in rows]
            out["mcts_summary"].append({
                "budget": b, "runs": len(rows), "modal_action": modal,
                "stability": round(cnt / len(rows), 3),
                "agrees_with_minimax": None if ref is None else round(
                    sum(r["action"] == ref for r in rows) / len(rows), 3),
                "value_mean": statistics.fmean(vals) if vals else None,
                "value_sd": _sd(vals) if vals else None,
                "runtime_ms_mean": statistics.fmean(rts),
                "nodes_expanded_mean": statistics.fmean(r["stats"]["nodes_expanded"] for r in rows),
                "nodes_visited_mean": statistics.fmean(r["stats"]["nodes_visited"] for r in rows),
            })
    out = clean(out)
    summary = {"checks": out.get("checks"), "mcts_summary": out["mcts_summary"],
               **{a: {"value": v["value"], "nodes_visited": v["stats"]["nodes_visited"]}
                  for a, v in out["results"].items()}}
    total_ms = sum(v["stats"]["runtime_ms"] for v in out["results"].values()) + sum(
        r["stats"]["runtime_ms"] for r in out["mcts"])
    # search-tree traces are large and only used for the live view: not stored with the run
    stored = {**out, "results": {a: {k: v for k, v in x.items() if k != "trace"}
                                 for a, x in out["results"].items()},
              "mcts": [{k: v for k, v in m.items() if k != "trace"} for m in out["mcts"]]}
    out["run_id"] = _store(db, "decision", req.graph, req.scenario, ",".join(req.algorithms),
                           req.seed, total_ms, req.model_dump(), summary, stored)
    return out


def list_runs(db: Session, limit: int = 50) -> list[dict]:
    _ensure_table()
    rows = db.scalars(select(AdversarialRun).order_by(AdversarialRun.id.desc()).limit(limit)).all()
    return [{"id": r.id, "created_at": r.created_at.isoformat(), "kind": r.kind,
             "source": r.source, "graph": r.graph, "scenario": r.scenario,
             "algorithm": r.algorithm, "seed": r.seed, "runtime_ms": r.runtime_ms,
             "summary": r.summary} for r in rows]


def get_run(db: Session, run_id: int) -> dict:
    _ensure_table()
    r = db.get(AdversarialRun, run_id)
    if r is None:
        raise HTTPException(404, "run not found")
    return {"id": r.id, "created_at": r.created_at.isoformat(), "kind": r.kind,
            "source": r.source, "config": r.config, "summary": r.summary, "result": r.result}


def benchmarks() -> dict:
    if not RESULTS_FILE.exists():
        raise HTTPException(404, "No precomputed benchmarks yet. Generate them with "
                                 "`python -m app.experiments.benchmark`.")
    with open(RESULTS_FILE, encoding="utf-8") as fh:
        data = json.load(fh)
    data["result_source"] = "precomputed"
    return data
