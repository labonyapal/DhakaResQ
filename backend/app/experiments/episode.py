"""Live game loop: the Emergency Coordinator and the Disruption Agent alternate until the game ends.

MAX turn: the chosen algorithm searches the coordinator's view (REPORTED information only) and
          the vehicle drives the selected leg in the real state (ACTUAL costs are incurred and the
          true condition of each driven segment becomes known).
MIN turn: the Disruption Agent (knows the ACTUAL state) applies its policy.

Every turn is recorded so the frontend can replay the episode: positions, planned / alternative
routes, the disruption and its ACTUAL vs REPORTED effect, the coordinator's response and the
search statistics. A no-disruption baseline (same conditions, same seed, MIN never acts) is run
for the before/after comparison.
"""

from __future__ import annotations

import random
import time

from app.disruption import policies
from app.disruption.actions import ACTION_INFO, NOOP
from app.disruption.scenarios import SCENARIOS, Scenario
from app.graph.game_graph import GameGraph
from app.graph.objective import Weights, edge_breakdown, minutes
from app.graph.road_state import generate_base, misreported
from app.search.engine import ALGORITHM_LABEL, SearchConfig, run_search
from app.search.game import MAX, AdversarialGame, GameConfig, GameState, MaxAction

INF = float("inf")


def _r(x: float, k: int = 4):
    return None if x is None or x != x or x in (INF, -INF) else round(x, k)


def build_game(gg: GameGraph, scenario: Scenario, seed: int, weights: Weights,
               gcfg: GameConfig, source: int | None = None, target: int | None = None):
    src = gg.source if source is None else source
    dst = gg.target if target is None else target
    base = generate_base(gg, scenario.profile, seed, focus=(src, dst))
    return AdversarialGame(gg, base, weights, scenario, gcfg, source=src, target=dst)


def edge_record(game: AdversarialGame, e: int, act: dict, rep: dict) -> dict:
    gg = game.gg
    a, r = game.cond(act, e), game.cond(rep, e)
    return {
        "edge": e, "name": gg.ename[e] or "(unnamed road)", "class": gg.ecls[e],
        "length_m": round(gg.elen[e], 1),
        "actual": a.as_dict(), "reported": r.as_dict(),
        "misreported": misreported(a, r),
        "actual_cost": _r(game.cost(e, a)), "reported_cost": _r(game.cost(e, r)),
        "actual_breakdown": edge_breakdown(gg.elen[e], gg.espeed[e], a, game.W),
    }


def _overrides(game: AdversarialGame, s: GameState) -> list[dict]:
    edges = sorted(set(s.act) | set(s.rep))
    return [edge_record(game, e, s.act, s.rep) for e in edges]


def _route_minutes(game: AdversarialGame, layer: dict, edges) -> float:
    gg = game.gg
    return sum(minutes(gg.elen[e], gg.espeed[e], game.cond(layer, e)) for e in edges)


def play(game: AdversarialGame, algorithm: str, scfg: SearchConfig, policy: str, seed: int,
         record: bool = True) -> dict:
    gg = game.gg
    rng = random.Random(seed * 7919 + 17)
    s = game.initial_state()
    turns: list[dict] = []
    totals = {"decisions": 0, "nodes_visited": 0, "nodes_expanded": 0, "terminal_evals": 0,
              "pruned_branches": 0, "rollouts": 0, "runtime_ms": 0.0, "graph_searches": 0,
              "incomplete_searches": 0}
    initial_plan = None
    reroutes = 0
    disruptions: dict[str, int] = {}
    misled_driven: list[int] = []
    t0 = time.perf_counter()
    while True:
        reason = game.terminal_reason(s)
        if reason:
            break
        if s.player == MAX:
            view = game.coordinator_view(s)
            res = run_search(algorithm, game, view, scfg, seed=seed * 1000 + s.turn)
            st = res.stats
            totals["decisions"] += 1
            for k in ("nodes_visited", "nodes_expanded", "terminal_evals", "pruned_branches",
                      "rollouts", "graph_searches"):
                totals[k] += getattr(st, k)
            totals["runtime_ms"] += st.runtime_ms
            a: MaxAction | None = res.action
            if a is None:  # incomplete search: fall back to the best-estimated option, recorded
                totals["incomplete_searches"] += 1
                a = game.legal_actions(view)[0]
            options = game.legal_actions(view)
            if initial_plan is None:
                initial_plan = {
                    "edges": list(a.route_edges),
                    "coords": gg.path_coords(s.pos, a.route_edges) if record else None,
                    "estimated_cost": _r(a.est_cost),
                    "actual_cost_t0": _r(game.route_cost(s.act, a.route_edges)),
                    "km": _r(sum(gg.elen[e] for e in a.route_edges) / 1000, 3),
                }
            if a.kind == "reroute":
                reroutes += 1
            misled = [e for e in a.leg_edges if game.cond(s.act, e) != game.cond(s.rep, e)]
            misled_driven.extend(misled)
            leg_act = game.route_cost(s.act, a.leg_edges)
            leg_rep = game.route_cost(s.rep, a.leg_edges)
            entry = {
                "turn": s.turn + 1, "player": MAX, "algorithm": algorithm,
                "position": s.pos, "action": a.key, "kind": a.kind,
                "first_edge": a.first_edge, "estimated_utility": _r(res.value),
                "planned_route_estimated_cost": _r(a.est_cost),
                "planned_route_actual_cost": _r(game.route_cost(s.act, a.route_edges)),
                "leg_actual_cost": _r(leg_act), "leg_reported_cost": _r(leg_rep),
                "leg_km": _r(sum(gg.elen[e] for e in a.leg_edges) / 1000, 3),
                "misreported_segments_driven": misled,
                "stats": st.as_dict(), "search_completed": res.completed, "note": res.note,
                "root": [{**row, "value": _r(row.get("value")),
                          "mean_utility": _r(row.get("mean_utility")),
                          "mean_reward": _r(row.get("mean_reward"))} for row in res.root],
            }
            if record:
                entry["leg_coords"] = gg.path_coords(s.pos, a.leg_edges)
                entry["planned_route_coords"] = gg.path_coords(s.pos, a.route_edges)
                entry["alternatives"] = [
                    {"action": o.key, "kind": o.kind, "estimated_cost": _r(o.est_cost),
                     "actual_cost": _r(game.route_cost(s.act, o.route_edges)),
                     "coords": gg.path_coords(s.pos, o.route_edges)}
                    for o in options if o.key != a.key]
            s = game.apply(s, a)
            if record:
                entry["position_after"] = s.pos
                entry["position_after_latlon"] = [gg.lat[s.pos], gg.lon[s.pos]]
                entry["overrides_after"] = _overrides(game, s)
            turns.append(entry)
        else:
            act_before, rep_before = s.act, s.rep
            ma, table = policies.choose(policy, game, s, rng)
            s2 = game.apply(s, ma)
            entry = {"turn": s.turn, "player": "MIN", "policy": policy, "action": ma.key,
                     "kind": ma.kind, "label": ACTION_INFO[ma.kind]["label"],
                     "layer": ACTION_INFO[ma.kind]["layer"], "edge": ma.edge,
                     "edges": list(ma.edges), "variant": ma.variant or None}
            if ma.kind != NOOP:
                disruptions[ma.kind] = disruptions.get(ma.kind, 0) + 1
                e = ma.edge
                entry["before"] = {"actual": game.cond(act_before, e).as_dict(),
                                   "reported": game.cond(rep_before, e).as_dict()}
                entry["after"] = {"actual": game.cond(s2.act, e).as_dict(),
                                  "reported": game.cond(s2.rep, e).as_dict()}
                entry["misleading"] = any(misreported(game.cond(s2.act, x), game.cond(s2.rep, x))
                                          for x in ma.edges)
                entry["edge_name"] = gg.ename[e] or "(unnamed road)"
                entry["stretch_m"] = round(sum(gg.elen[x] for x in ma.edges), 1)
                if record:
                    entry["edge_coords"] = [gg.edge_coords(x) for x in ma.edges]
            if record:
                entry["policy_table"] = table[:20]
                entry["overrides_after"] = _overrides(game, s2)
            s = s2
            turns.append(entry)
    path = list(s.path_edges)
    result = {
        "termination": reason,
        "reached_destination": reason == "destination",
        "turns": turns,
        "final_route": {
            "edges": path,
            "coords": gg.path_coords(game.source, path) if record else None,
            "km": _r(sum(gg.elen[e] for e in path) / 1000, 3),
            "actual_cost": _r(s.trav_act),
            "estimated_cost": _r(s.trav_rep),
            "estimation_gap": _r(s.trav_act - s.trav_rep),
            "actual_minutes": _r(_route_minutes(game, s.act, path), 2),
            "actual_utility": _r(-s.trav_act),
            "estimated_utility": _r(-s.trav_rep),
        },
        "initial_plan": initial_plan,
        "reroutes": reroutes,
        "disruptions": disruptions,
        "misreported_segments_driven": sorted(set(misled_driven)),
        "totals": {**totals, "runtime_ms": round(totals["runtime_ms"], 1)},
        "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
        "final_overrides": _overrides(game, s) if record else None,
    }
    return result


def run_episode(gg: GameGraph, scenario_key: str, algorithm: str, scfg: SearchConfig,
                gcfg: GameConfig, weights: Weights, policy: str = "greedy", seed: int = 1,
                source: int | None = None, target: int | None = None,
                with_baseline: bool = True, record: bool = True) -> dict:
    scenario = SCENARIOS[scenario_key]
    game = build_game(gg, scenario, seed, weights, gcfg, source, target)
    out = {
        "graph": gg.info(),
        "scenario": scenario.as_dict(),
        "algorithm": algorithm, "algorithm_label": ALGORITHM_LABEL[algorithm],
        "search_config": scfg.as_dict(), "game_config": gcfg.as_dict(),
        "weights": weights.as_dict(), "disruption_params": game.dp.as_dict(),
        "disruption_policy": policy, "seed": seed,
        "source": game.source, "target": game.target,
        "source_latlon": [gg.lat[game.source], gg.lon[game.source]],
        "target_latlon": [gg.lat[game.target], gg.lon[game.target]],
        "simulated": True,
    }
    out.update(play(game, algorithm, scfg, policy, seed, record))
    if with_baseline:
        bgame = build_game(gg, scenario.baseline(), seed, weights, gcfg, game.source, game.target)
        b = play(bgame, algorithm, scfg, policy, seed, record)
        out["baseline"] = {"termination": b["termination"], "final_route": b["final_route"],
                           "reroutes": b["reroutes"], "totals": b["totals"]}
        fa, fb = out["final_route"]["actual_cost"], b["final_route"]["actual_cost"]
        out["comparison"] = {
            "baseline_actual_cost": fb, "adversarial_actual_cost": fa,
            "cost_increase": _r(fa - fb) if fa is not None and fb is not None else None,
            "cost_increase_pct": _r(100 * (fa - fb) / fb, 2) if fa and fb else None,
            "baseline_estimated_utility": b["final_route"]["estimated_utility"],
            "adversarial_estimated_utility": out["final_route"]["estimated_utility"],
            "estimated_utility_change": _r((out["final_route"]["estimated_utility"] or 0)
                                           - (b["final_route"]["estimated_utility"] or 0)),
        }
    return out
