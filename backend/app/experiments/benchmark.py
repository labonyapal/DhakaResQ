"""Precomputed Assignment 3 benchmarks (actual executions, measured statistics).

    python -m app.experiments.benchmark            # full suite (~15-30 min)
    python -m app.experiments.benchmark --quick    # small smoke suite (~1 min)

1. Benchmark graphs - subsets of the real Dhaka OSM graph (200 ... 10,000 vertices) are
   (re)extracted and stored in data/benchmarks/graphs; the full graph is always included.
2. Minimax vs Alpha-Beta - same root decision, same depth, same action order, cold caches.
3. MCTS rollout budgets - several budgets x condition seeds x MCTS seeds; decision quality is
   the exact minimax value of the action MCTS chose (from experiment 2) minus the optimum.
4. Scenario episodes - full games for scenarios A-I, every algorithm, with the no-disruption
   baseline of the same conditions.

Everything is written to data/benchmarks/results/a3_benchmarks.json (configuration, seeds,
timestamps, raw rows and aggregates) and summarised in docs/results_a3/results.md. If a search
exceeds the time limit it is recorded as incomplete - no value is ever invented.
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.disruption.scenarios import SCENARIOS
from app.experiments.episode import build_game, run_episode
from app.graph import game_graph as ggm
from app.graph.objective import Weights
from app.search.engine import SearchConfig, run_search
from app.search.game import GameConfig
from app.services.adversarial_service import RESULTS_FILE, clean, default_leg

DOCS_DIR = settings.data_dir.parent / "docs" / "results_a3"

FULL_CONFIG = {
    "graphs": ["bench-200", "bench-500", "bench-1000", "bench-3000", "bench-10000", "full"],
    "search_scenario": "combined",
    "depths": [2, 3, 4, 5],
    "condition_seeds": [1, 2, 3],
    "mcts_depth": 4,
    "mcts_budgets": [50, 100, 200, 400],
    "mcts_seeds": [1, 2, 3, 4, 5],
    "uct_c": 0.7,
    "episode_graphs": ["bench-3000", "full"],
    "episode_algorithms": ["minimax", "alphabeta", "mcts"],
    "episode_seeds": [1, 2, 3],
    "episode_depth": 4,
    "episode_rollouts": 200,
    "policy": "greedy",
    "time_limit_s": 120.0,
    "max_branch": 3,
    "disruption_budget": 4,
}
QUICK_CONFIG = {**FULL_CONFIG, "graphs": ["bench-200", "bench-1000"], "depths": [2, 3, 4],
                "condition_seeds": [1, 2], "mcts_budgets": [50, 100, 200], "mcts_seeds": [1, 2],
                "episode_graphs": ["bench-1000"], "episode_seeds": [1],
                "episode_rollouts": 100}


def _mean(xs):
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    return statistics.fmean(xs) if xs else None


def _sd(xs):
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    return statistics.stdev(xs) if len(xs) > 1 else (0.0 if xs else None)


def _log(msg: str) -> None:
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def make_game(gg, scenario: str, seed: int, cfg: dict):
    gcfg = GameConfig(max_branch=cfg["max_branch"], disruption_budget=cfg["disruption_budget"],
                      leg_m=default_leg(gg, gg.source, gg.target))
    return build_game(gg, SCENARIOS[scenario], seed, Weights(), gcfg), gcfg


def search_experiments(cfg: dict) -> tuple[list[dict], dict]:
    rows, ref = [], {}
    for gname in cfg["graphs"]:
        gg = ggm.load_game_graph(gname)
        for seed in cfg["condition_seeds"]:
            game, gcfg = make_game(gg, cfg["search_scenario"], seed, cfg)
            root = game.coordinator_view(game.initial_state())
            for depth in cfg["depths"]:
                pair = {}
                for alg in ("minimax", "alphabeta"):
                    game.clear_cache()
                    r = run_search(alg, game, root, SearchConfig(depth=depth,
                                                                 time_limit_s=cfg["time_limit_s"]))
                    st = r.stats.as_dict()
                    row = {"experiment": "minimax_vs_alphabeta", "graph": gname,
                           "nodes": gg.n_nodes, "edges": gg.n_edges, "seed": seed, "depth": depth,
                           "algorithm": alg, "completed": r.completed, "note": r.note,
                           "value": r.value if r.completed else None,
                           "action": r.action.key if r.action else None,
                           "route_km": (sum(gg.elen[e] for e in r.action.route_edges) / 1000
                                        if r.action else None),
                           "leg_m": gcfg.leg_m, **{k: st[k] for k in (
                               "nodes_visited", "nodes_expanded", "terminal_evals", "max_depth",
                               "runtime_ms", "pruned_branches", "cutoffs", "pruning_pct",
                               "children_generated", "graph_searches")}}
                    rows.append(row)
                    pair[alg] = (r, row)
                    if alg == "minimax" and depth == cfg["mcts_depth"] and r.completed:
                        ref[(gname, seed)] = {x["action"]: x["value"] for x in r.root}
                mm, ab = pair["minimax"][1], pair["alphabeta"][1]
                if mm["completed"] and ab["completed"]:
                    ab["same_value_as_minimax"] = abs(mm["value"] - ab["value"]) <= 1e-9
                    ab["same_action_as_minimax"] = mm["action"] == ab["action"]
                    ab["node_reduction_pct"] = 100 * (mm["nodes_visited"] - ab["nodes_visited"]) / mm["nodes_visited"]
                _log(f"{gname} seed {seed} depth {depth}: minimax {mm['nodes_visited']} nodes "
                     f"{mm['runtime_ms']:.0f} ms | alpha-beta {ab['nodes_visited']} nodes "
                     f"{ab['runtime_ms']:.0f} ms")
    return rows, ref


def mcts_experiments(cfg: dict, ref: dict) -> list[dict]:
    rows = []
    for gname in cfg["graphs"]:
        gg = ggm.load_game_graph(gname)
        for seed in cfg["condition_seeds"]:
            game, _ = make_game(gg, cfg["search_scenario"], seed, cfg)
            root = game.coordinator_view(game.initial_state())
            exact = ref.get((gname, seed))
            best = max(exact.values()) if exact else None
            for budget in cfg["mcts_budgets"]:
                for ms in cfg["mcts_seeds"]:
                    game.clear_cache()
                    r = run_search("mcts", game, root, SearchConfig(
                        depth=cfg["mcts_depth"], rollouts=budget, uct_c=cfg["uct_c"],
                        time_limit_s=cfg["time_limit_s"]), seed=ms)
                    st = r.stats.as_dict()
                    key = r.action.key if r.action else None
                    rows.append({
                        "experiment": "mcts_budget", "graph": gname, "nodes": gg.n_nodes,
                        "edges": gg.n_edges, "seed": seed, "mcts_seed": ms, "budget": budget,
                        "depth": cfg["mcts_depth"], "completed": r.completed, "note": r.note,
                        "action": key, "estimated_value": r.value,
                        "minimax_value_of_action": exact.get(key) if exact else None,
                        "regret": (best - exact[key]) if exact and key in exact else None,
                        "optimal_action": (exact.get(key) == best) if exact and key in exact else None,
                        "root_visits": {x["action"]: x["visits"] for x in r.root},
                        **{k: st[k] for k in ("nodes_visited", "nodes_expanded", "rollouts",
                                              "rollout_steps", "selections", "expansions",
                                              "backpropagations", "max_depth", "runtime_ms",
                                              "graph_searches")}})
            _log(f"MCTS {gname} seed {seed}: done")
    return rows


def episode_experiments(cfg: dict) -> list[dict]:
    rows = []
    for gname in cfg["episode_graphs"]:
        gg = ggm.load_game_graph(gname)
        gcfg = GameConfig(max_branch=cfg["max_branch"], disruption_budget=cfg["disruption_budget"],
                          leg_m=default_leg(gg, gg.source, gg.target))
        for sc in SCENARIOS:
            for alg in cfg["episode_algorithms"]:
                for seed in cfg["episode_seeds"]:
                    scfg = SearchConfig(depth=cfg["episode_depth"], rollouts=cfg["episode_rollouts"],
                                        uct_c=cfg["uct_c"], time_limit_s=cfg["time_limit_s"])
                    r = run_episode(gg, sc, alg, scfg, gcfg, Weights(), cfg["policy"], seed,
                                    record=False)
                    f, c = r["final_route"], r["comparison"]
                    first = r["turns"][0] if r["turns"] else {}
                    rows.append({
                        "experiment": "scenario_episode", "graph": gname, "nodes": gg.n_nodes,
                        "edges": gg.n_edges, "scenario": sc, "letter": SCENARIOS[sc].letter,
                        "algorithm": alg, "seed": seed, "termination": r["termination"],
                        "actual_cost": f["actual_cost"], "estimated_cost": f["estimated_cost"],
                        "estimation_gap": f["estimation_gap"], "km": f["km"],
                        "actual_minutes": f["actual_minutes"],
                        "baseline_actual_cost": c["baseline_actual_cost"],
                        "cost_increase": c["cost_increase"],
                        "cost_increase_pct": c["cost_increase_pct"],
                        "initial_plan_estimated_cost": (r["initial_plan"] or {}).get("estimated_cost"),
                        "reroutes": r["reroutes"], "disruptions": r["disruptions"],
                        "misreported_segments_driven": len(r["misreported_segments_driven"]),
                        "decisions": r["totals"]["decisions"],
                        "nodes_visited": r["totals"]["nodes_visited"],
                        "nodes_expanded": r["totals"]["nodes_expanded"],
                        "pruned_branches": r["totals"]["pruned_branches"],
                        "rollouts": r["totals"]["rollouts"],
                        "search_runtime_ms": r["totals"]["runtime_ms"],
                        "incomplete_searches": r["totals"]["incomplete_searches"],
                        "first_decision_nodes": (first.get("stats") or {}).get("nodes_visited"),
                    })
                _log(f"episodes {gname} {sc} {alg}: done")
    return rows


def aggregate(search_rows, mcts_rows, ep_rows) -> dict:
    agg: dict = {"search": [], "mcts": [], "scenarios": []}
    g = defaultdict(list)
    for r in search_rows:
        g[(r["graph"], r["nodes"], r["edges"], r["depth"], r["algorithm"])].append(r)
    for (gname, n, m, depth, alg), rs in sorted(g.items(), key=lambda kv: (kv[0][1], kv[0][3], kv[0][4])):
        done = [r for r in rs if r["completed"]]
        agg["search"].append({
            "graph": gname, "nodes": n, "edges": m, "depth": depth, "algorithm": alg,
            "runs": len(rs), "completed": len(done),
            "nodes_visited_mean": _mean([r["nodes_visited"] for r in done]),
            "nodes_visited_sd": _sd([r["nodes_visited"] for r in done]),
            "nodes_expanded_mean": _mean([r["nodes_expanded"] for r in done]),
            "terminal_evals_mean": _mean([r["terminal_evals"] for r in done]),
            "pruned_branches_mean": _mean([r["pruned_branches"] for r in done]),
            "pruning_pct_mean": _mean([r["pruning_pct"] for r in done]),
            "node_reduction_pct_mean": _mean([r.get("node_reduction_pct") for r in done]),
            "runtime_ms_mean": _mean([r["runtime_ms"] for r in done]),
            "runtime_ms_sd": _sd([r["runtime_ms"] for r in done]),
            "value_mean": _mean([r["value"] for r in done]),
            "all_same_value": (all(r.get("same_value_as_minimax") for r in done)
                               if alg == "alphabeta" and done else None),
        })
    g = defaultdict(list)
    for r in mcts_rows:
        g[(r["graph"], r["nodes"], r["edges"], r["budget"])].append(r)
    for (gname, n, m, b), rs in sorted(g.items(), key=lambda kv: (kv[0][1], kv[0][3])):
        by_seed = defaultdict(list)
        for r in rs:
            by_seed[r["seed"]].append(r["action"])
        stab = [Counter(a).most_common(1)[0][1] / len(a) for a in by_seed.values()]
        agg["mcts"].append({
            "graph": gname, "nodes": n, "edges": m, "budget": b, "runs": len(rs),
            "estimated_value_mean": _mean([r["estimated_value"] for r in rs]),
            "estimated_value_sd": _sd([r["estimated_value"] for r in rs]),
            "regret_mean": _mean([r["regret"] for r in rs]),
            "optimal_action_rate": _mean([1.0 if r["optimal_action"] else 0.0 for r in rs
                                          if r["optimal_action"] is not None]),
            "decision_stability": _mean(stab),
            "nodes_expanded_mean": _mean([r["nodes_expanded"] for r in rs]),
            "nodes_visited_mean": _mean([r["nodes_visited"] for r in rs]),
            "runtime_ms_mean": _mean([r["runtime_ms"] for r in rs]),
            "runtime_ms_sd": _sd([r["runtime_ms"] for r in rs]),
        })
    g = defaultdict(list)
    for r in ep_rows:
        g[(r["graph"], r["nodes"], r["scenario"], r["letter"], r["algorithm"])].append(r)
    for (gname, n, sc, letter, alg), rs in sorted(g.items(), key=lambda kv: (kv[0][1], kv[0][3], kv[0][4])):
        agg["scenarios"].append({
            "graph": gname, "nodes": n, "scenario": sc, "letter": letter, "algorithm": alg,
            "runs": len(rs),
            "reached_rate": _mean([1.0 if r["termination"] == "destination" else 0.0 for r in rs]),
            "actual_cost_mean": _mean([r["actual_cost"] for r in rs]),
            "actual_cost_sd": _sd([r["actual_cost"] for r in rs]),
            "baseline_actual_cost_mean": _mean([r["baseline_actual_cost"] for r in rs]),
            "cost_increase_pct_mean": _mean([r["cost_increase_pct"] for r in rs]),
            "estimated_cost_mean": _mean([r["estimated_cost"] for r in rs]),
            "estimation_gap_mean": _mean([r["estimation_gap"] for r in rs]),
            "reroutes_mean": _mean([r["reroutes"] for r in rs]),
            "disruptions_mean": _mean([sum(r["disruptions"].values()) for r in rs]),
            "misreported_driven_mean": _mean([r["misreported_segments_driven"] for r in rs]),
            "nodes_visited_mean": _mean([r["nodes_visited"] for r in rs]),
            "search_runtime_ms_mean": _mean([r["search_runtime_ms"] for r in rs]),
        })
    return agg


def _f(x, k=2):
    return "—" if x is None else f"{x:,.{k}f}"


def write_markdown(data: dict, name: str = "results.md") -> Path:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    a = data["aggregates"]
    L = ["# Assignment 3 – precomputed benchmark results", "",
         f"Generated {data['generated_at']} by `python -m app.experiments.benchmark` "
         f"(Python {data['environment']['python']}, {data['environment']['platform']}). "
         "All values are measured from real executions; raw rows are in "
         "`data/benchmarks/results/a3_benchmarks.json`. Road attributes are SIMULATED.", "",
         "## Graphs", "", "| graph | vertices | road segments | directed arcs | kind |",
         "|---|---:|---:|---:|---|"]
    for gi in data["graphs"]:
        L.append(f"| {gi['name']} | {gi['nodes']:,} | {gi['edges']:,} | {gi['arcs']:,} | "
                 f"{'FULL Dhaka network' if gi['is_full_network'] else 'subset (benchmark)'} |")
    L += ["", f"## Minimax vs Alpha-Beta (scenario `{data['config']['search_scenario']}`, root "
          f"decision, mean over condition seeds {data['config']['condition_seeds']})", "",
          "| graph | depth | algorithm | completed | nodes visited | expanded | leaf evals | "
          "pruned branches | pruning % | node reduction % | runtime ms | value |",
          "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in a["search"]:
        L.append(f"| {r['graph']} | {r['depth']} | {r['algorithm']} | {r['completed']}/{r['runs']} | "
                 f"{_f(r['nodes_visited_mean'], 1)} | {_f(r['nodes_expanded_mean'], 1)} | "
                 f"{_f(r['terminal_evals_mean'], 1)} | {_f(r['pruned_branches_mean'], 1)} | "
                 f"{_f(r['pruning_pct_mean'], 1)} | {_f(r['node_reduction_pct_mean'], 1)} | "
                 f"{_f(r['runtime_ms_mean'], 1)} | {_f(r['value_mean'], 3)} |")
    L += ["", f"## MCTS rollout budgets (depth {data['config']['mcts_depth']}, "
          f"{len(data['config']['condition_seeds'])} condition seeds × "
          f"{len(data['config']['mcts_seeds'])} MCTS seeds)", "",
          "| graph | rollouts | est. value (mean ± sd) | regret vs minimax | optimal-action rate | "
          "stability | nodes expanded | runtime ms |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in a["mcts"]:
        L.append(f"| {r['graph']} | {r['budget']} | {_f(r['estimated_value_mean'], 3)} ± "
                 f"{_f(r['estimated_value_sd'], 3)} | {_f(r['regret_mean'], 3)} | "
                 f"{_f(r['optimal_action_rate'], 2)} | {_f(r['decision_stability'], 2)} | "
                 f"{_f(r['nodes_expanded_mean'], 1)} | {_f(r['runtime_ms_mean'], 1)} |")
    L += ["", f"## Scenario episodes (policy `{data['config']['policy']}`, depth "
          f"{data['config']['episode_depth']}, MCTS {data['config']['episode_rollouts']} rollouts, "
          f"seeds {data['config']['episode_seeds']})", "",
          "| graph | scenario | algorithm | reached | actual cost | baseline cost | Δ % | "
          "estimated cost | gap (actual − est.) | reroutes | disruptions | nodes visited | "
          "search ms |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in a["scenarios"]:
        L.append(f"| {r['graph']} | {r['letter']} {r['scenario']} | {r['algorithm']} | "
                 f"{_f(r['reached_rate'], 2)} | {_f(r['actual_cost_mean'])} | "
                 f"{_f(r['baseline_actual_cost_mean'])} | {_f(r['cost_increase_pct_mean'], 1)} | "
                 f"{_f(r['estimated_cost_mean'])} | {_f(r['estimation_gap_mean'])} | "
                 f"{_f(r['reroutes_mean'], 1)} | {_f(r['disruptions_mean'], 1)} | "
                 f"{_f(r['nodes_visited_mean'], 0)} | {_f(r['search_runtime_ms_mean'], 0)} |")
    path = DOCS_DIR / name
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    return path


def run(cfg: dict, rebuild_graphs: bool = True, quick: bool = False) -> dict:
    t0 = time.perf_counter()
    if rebuild_graphs:
        sizes = [int(g.split("-")[1]) for g in cfg["graphs"] if g.startswith("bench-")]
        for rec in ggm.build_benchmark_graphs(sizes):
            _log(f"extracted {rec['name']}: {rec['nodes']} vertices, {rec['edges']} segments")
    graphs = [ggm.load_game_graph(g).info() | {"arcs": ggm.load_game_graph(g).n_arcs}
              for g in sorted(set(cfg["graphs"]) | set(cfg["episode_graphs"]),
                              key=lambda n: ggm.load_game_graph(n).n_nodes)]
    search_rows, ref = search_experiments(cfg)
    mcts_rows = mcts_experiments(cfg, ref)
    ep_rows = episode_experiments(cfg)
    data = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "result_source": "precomputed",
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "note": "pure-Python implementation, single thread"},
        "config": cfg, "weights": Weights().as_dict(), "game_config": GameConfig().as_dict(),
        "graphs": graphs,
        "rows": {"search": search_rows, "mcts": mcts_rows, "episodes": ep_rows},
        "aggregates": aggregate(search_rows, mcts_rows, ep_rows),
        "total_seconds": round(time.perf_counter() - t0, 1),
        "notice": "Measured results of real executions. Road attributes are simulated; "
                  "benchmark graphs other than 'full' are subsets of the Dhaka OSM network.",
    }
    data = clean(data)
    # the quick smoke suite never overwrites the full precomputed results used by the UI
    out = RESULTS_FILE.with_name("a3_benchmarks_quick.json") if quick else RESULTS_FILE
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    md = write_markdown(data, "results_quick.md" if quick else "results.md")
    _log(f"wrote {out} and {md} in {data['total_seconds']} s")
    return data


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="small smoke suite")
    ap.add_argument("--no-rebuild", action="store_true", help="reuse stored benchmark graphs")
    args = ap.parse_args(argv)
    run(QUICK_CONFIG if args.quick else FULL_CONFIG, rebuild_graphs=not args.no_rebuild,
        quick=args.quick)


if __name__ == "__main__":
    sys.exit(main())
