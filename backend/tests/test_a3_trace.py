"""Assignment 3 - search-tree traces (visualisation only) never change the search."""

import pytest

from app.search.engine import SearchConfig, run_search
from app.search.game import MAX, MIN
from app.search.trace import TreeTrace
from tests.a3_helpers import grid_game


def _root(game):
    return game.coordinator_view(game.initial_state())


def _kinds(trace, kind):
    return [e for e in trace.events if e[0] == kind]


@pytest.mark.parametrize("alg", ["minimax", "alphabeta", "mcts"])
@pytest.mark.parametrize("scenario", ["combined", "blockage"])
def test_tracing_does_not_change_the_result(alg, scenario):
    cfg = SearchConfig(depth=3, rollouts=60)
    plain = run_search(alg, grid_game(scenario), _root(grid_game(scenario)), cfg, seed=2)
    game = grid_game(scenario)
    tr = TreeTrace()
    traced = run_search(alg, game, _root(game), cfg, seed=2, tracer=tr)
    assert traced.action.key == plain.action.key
    assert traced.value == pytest.approx(plain.value)
    assert traced.stats.nodes_visited == plain.stats.nodes_visited
    assert not tr.truncated and tr.nodes[0]["parent"] is None


@pytest.mark.parametrize("alg", ["minimax", "alphabeta"])
def test_minimax_style_trace_matches_stats(alg):
    game = grid_game("combined")
    tr = TreeTrace()
    r = run_search(alg, game, _root(game), SearchConfig(depth=4), tracer=tr)
    assert len(_kinds(tr, "visit")) == r.stats.nodes_visited
    assert len(_kinds(tr, "leaf")) == r.stats.terminal_evals
    pruned = sum(len(e[3]) for e in _kinds(tr, "cut"))
    assert pruned == r.stats.pruned_branches
    assert len(tr.nodes) == r.stats.nodes_visited + pruned
    # players alternate along every edge and the decision names a root child with the root value
    for n in tr.nodes[1:]:
        assert n["player"] != tr.nodes[n["parent"]]["player"]
        assert n["ply"] == tr.nodes[n["parent"]]["ply"] + 1
    dec = tr.events[-1]
    assert dec[0] == "decide" and tr.nodes[dec[2]]["key"] == r.action.key
    assert dec[3] == pytest.approx(r.value, abs=1e-4)  # trace values are rounded to 4 dp
    if alg == "minimax":
        assert pruned == 0
    else:
        assert all(tr.nodes[c]["player"] in (MAX, MIN) for e in _kinds(tr, "cut") for c in e[3])


def test_mcts_trace_matches_stats():
    game = grid_game("combined")
    tr = TreeTrace()
    r = run_search("mcts", game, _root(game), SearchConfig(depth=4, rollouts=80), seed=3, tracer=tr)
    assert len(_kinds(tr, "select")) == r.stats.selections == 80
    assert len(_kinds(tr, "back")) == r.stats.backpropagations == 80
    assert len(_kinds(tr, "expand")) == r.stats.expansions == len(tr.nodes) - 1
    assert sum(e[1] for e in _kinds(tr, "sim")) == r.stats.rollout_steps
    for e in _kinds(tr, "sim"):
        assert len(e[4]) == e[1]  # every rollout move is recorded with its player
        assert all(p != q for (p, _), (q, _) in zip(e[4], e[4][1:]))
    for e in _kinds(tr, "select"):
        assert e[1][0] == 0  # every iteration starts at the root
    dec = tr.events[-1]
    assert dec[0] == "decide" and tr.nodes[dec[2]]["key"] == r.action.key


def test_trace_is_capped_and_stops_cleanly():
    game = grid_game("combined")
    tr = TreeTrace(max_nodes=25)
    r = run_search("minimax", game, _root(game), SearchConfig(depth=4), tracer=tr)
    assert r.completed and tr.truncated and len(tr.nodes) == 25
