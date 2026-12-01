"""Assignment 3 - Minimax, Alpha-Beta, MCTS, episodes and benchmark statistics."""

import pytest

from app.disruption.scenarios import SCENARIOS
from app.experiments import benchmark
from app.experiments.episode import build_game, run_episode
from app.graph import game_graph as ggm
from app.graph.objective import Weights
from app.search.alpha_beta import alphabeta_decision
from app.search.engine import SearchConfig, run_search
from app.search.game import MAX, GameConfig
from app.search.mcts import mcts_decision
from app.search.minimax import minimax_decision
from tests.a3_helpers import grid_game


def _root(game):
    return game.coordinator_view(game.initial_state())


def test_minimax_alternates_max_and_min(monkeypatch):
    game = grid_game("combined")
    seen = []
    orig = game.apply

    def spy(s, a):
        n = orig(s, a)
        seen.append((s.player, a.player, n.player))
        return n

    monkeypatch.setattr(game, "apply", spy)
    minimax_decision(game, _root(game), depth=4)
    assert seen
    for parent, mover, child in seen:
        assert parent == mover and child != parent


@pytest.mark.parametrize("scenario", ["combined", "blockage", "false_congestion", "waterlogging"])
@pytest.mark.parametrize("depth", [1, 2, 3, 4, 5])
def test_alphabeta_returns_the_minimax_value_and_action(scenario, depth):
    game = grid_game(scenario, n=5)
    root = _root(game)
    game.clear_cache()
    mm = minimax_decision(game, root, depth)
    game.clear_cache()
    ab = alphabeta_decision(game, root, depth)
    assert ab.value == mm.value
    assert ab.action.key == mm.action.key
    assert ab.stats.nodes_visited <= mm.stats.nodes_visited
    # exact node accounting: every explored child is visited once, pruned ones never
    assert mm.stats.nodes_visited - 1 == mm.stats.children_generated
    assert ab.stats.nodes_visited - 1 == ab.stats.children_generated - ab.stats.pruned_branches
    assert mm.stats.pruned_branches == 0
    assert ab.stats.max_depth <= depth


def test_alphabeta_prunes_on_real_dhaka_subset():
    gg = ggm.load_game_graph("bench-200")
    game = build_game(gg, SCENARIOS["combined"], 1, Weights(), GameConfig(leg_m=200))
    root = _root(game)
    mm = minimax_decision(game, root, 4)
    game.clear_cache()
    ab = alphabeta_decision(game, root, 4)
    assert ab.value == mm.value and ab.action.key == mm.action.key
    assert ab.stats.pruned_branches > 0 and ab.stats.cutoffs > 0
    assert ab.stats.nodes_visited < mm.stats.nodes_visited
    assert 0 < ab.stats.pruning_pct < 100


def test_minimax_root_values_identify_the_chosen_action():
    game = grid_game("combined", n=5)
    r = minimax_decision(game, _root(game), 3)
    best = max(row["value"] for row in r.root)
    assert r.value == best
    assert next(row for row in r.root if row["value"] == best)["action"] == r.action.key


def test_mcts_runs_all_four_phases_and_counts_them():
    game = grid_game("combined", n=5)
    r = mcts_decision(game, _root(game), rollouts=120, depth=4, seed=3)
    st = r.stats
    assert st.rollouts == st.selections == st.backpropagations == 120
    assert st.expansions == st.nodes_expanded - 1 > 0  # root + one node per expansion
    assert st.rollout_steps >= 0 and st.max_depth <= 4
    assert sum(row["visits"] for row in r.root) == 120  # every iteration passes a root child
    best = max(r.root, key=lambda row: row["visits"])
    assert r.action.key == best["action"], "decision = most visited child, not last rollout"


def test_mcts_is_reproducible_with_a_fixed_seed():
    game = grid_game("combined", n=5)
    a = mcts_decision(game, _root(game), rollouts=80, depth=4, seed=11)
    game.clear_cache()
    b = mcts_decision(game, _root(game), rollouts=80, depth=4, seed=11)
    assert a.action.key == b.action.key and a.value == b.value
    assert [r["visits"] for r in a.root] == [r["visits"] for r in b.root]


def test_search_respects_time_limit_and_reports_incomplete():
    gg = ggm.load_game_graph("bench-1000")
    game = build_game(gg, SCENARIOS["combined"], 1, Weights(), GameConfig(leg_m=250))
    r = run_search("minimax", game, _root(game), SearchConfig(depth=8, time_limit_s=0.05))
    assert not r.completed and r.action is None and "time limit" in r.note


def test_episode_alternates_turns_keeps_endpoints_and_is_reproducible():
    gg = ggm.load_game_graph("bench-500")
    kw = dict(scfg=SearchConfig(depth=3, rollouts=60), gcfg=GameConfig(leg_m=250),
              weights=Weights(), policy="greedy", seed=4)
    a = run_episode(gg, "combined", "alphabeta", **kw)
    b = run_episode(gg, "combined", "alphabeta", **kw)
    assert a["final_route"]["edges"] == b["final_route"]["edges"]
    assert a["final_route"]["actual_cost"] == b["final_route"]["actual_cost"]
    players = [t["player"] for t in a["turns"]]
    assert players[0] == MAX
    assert all(p != q for p, q in zip(players, players[1:]))
    assert a["source"] == gg.source and a["target"] == gg.target
    coords = a["final_route"]["coords"]
    assert coords[0] == pytest.approx([gg.lat[gg.source], gg.lon[gg.source]], abs=1e-4)
    if a["reached_destination"]:
        assert coords[-1] == pytest.approx([gg.lat[gg.target], gg.lon[gg.target]], abs=1e-4)
    assert "baseline" in a and a["baseline"]["final_route"]["estimation_gap"] == 0


def test_misinformation_episode_records_estimated_vs_actual():
    gg = ggm.load_game_graph("bench-1000")
    out = run_episode(gg, "false_congestion", "alphabeta", SearchConfig(depth=3),
                      GameConfig(leg_m=300), Weights(), "greedy", 1)
    lies = [t for t in out["turns"] if t["player"] == "MIN" and t["kind"] != "no_disruption"]
    for t in lies:
        assert t["layer"] == "reported"
        assert t["before"]["actual"] == t["after"]["actual"], "ACTUAL never changed by a lie"
        assert t["misleading"]
    f = out["final_route"]
    assert f["estimation_gap"] == pytest.approx(f["actual_cost"] - f["estimated_cost"], abs=1e-3)


def test_benchmark_statistics_come_from_real_executions():
    cfg = {**benchmark.QUICK_CONFIG, "graphs": ["bench-200"], "depths": [3],
           "condition_seeds": [2]}
    rows, ref = benchmark.search_experiments(cfg)
    gg = ggm.load_game_graph("bench-200")
    game, _ = benchmark.make_game(gg, cfg["search_scenario"], 2, cfg)
    for alg in ("minimax", "alphabeta"):
        game.clear_cache()
        r = run_search(alg, game, _root(game), SearchConfig(depth=3))
        row = next(x for x in rows if x["algorithm"] == alg)
        assert row["nodes_visited"] == r.stats.nodes_visited
        assert row["nodes_expanded"] == r.stats.nodes_expanded
        assert row["pruned_branches"] == r.stats.pruned_branches
        assert row["value"] == r.value


def test_benchmark_graphs_are_real_subsets_with_stated_sizes():
    infos = {g["name"]: g for g in ggm.available_graphs()}
    assert infos["full"]["nodes"] >= 45_000 and infos["full"]["is_full_network"]
    for n in (200, 500, 1000, 3000):
        gi = infos[f"bench-{n}"]
        assert gi["nodes"] >= n and not gi["is_full_network"]
        gg = ggm.load_game_graph(f"bench-{n}")
        assert gg.n_nodes == gi["nodes"] and gg.n_edges == gi["edges"]
        assert all(gg.parent.edge_u[ge] in (gg.gnode[gg.eu[le]], gg.gnode[gg.ev[le]])
                   for le, ge in enumerate(gg.gedge[:50]))
        comp = ggm.largest_scc(gg.n_nodes, gg.out_adj, gg.in_adj)
        assert len(comp) == gg.n_nodes, "subset is strongly connected"
