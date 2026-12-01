"""Assignment 3 - game model, road state, objective, disruption actions (controlled graphs)."""

import math

import pytest

from app.disruption.actions import (
    BLOCK, FALSE_CONGESTION, FALSE_SAFETY, NOOP, OVER, UNDER, DisruptionParams, apply_disruption,
)
from app.graph.objective import Weights, edge_cost
from app.graph.road_state import Cond
from app.search.game import MAX, MIN, MaxAction, MinAction
from tests.a3_helpers import grid_game


def _first_max(game, s):
    return game.legal_actions(s)[0]


def test_initial_state_and_fixed_endpoints():
    game = grid_game()
    s = game.initial_state()
    assert s.player == MAX and s.pos == game.source and s.act == {} and s.rep == {}
    for _ in range(6):
        if game.is_terminal(s):
            break
        s = game.apply(s, game.legal_actions(s)[0])
        assert s.source == game.source and s.target == game.target


def test_blocked_road_cannot_be_traversed_and_alternative_is_found():
    game = grid_game("blockage")
    s0 = game.initial_state()
    s_min = game.apply(s0, _first_max(game, s0))  # MIN to move
    before = game.analyze(s_min).options[0]
    target = before.route_edges[0]
    s_block = game.apply(s_min, MinAction(BLOCK, (target,)))
    assert s_block.act[target].blocked and s_block.rep[target].blocked
    assert math.isinf(game.layer_cost(s_block.act, target))
    opts = game.analyze(s_block).options
    assert opts, "an alternative route exists in the grid"
    assert all(target not in o.route_edges for o in opts)
    assert opts[0].est_cost >= before.est_cost
    for a in game.legal_actions(s_block):
        assert target not in a.leg_edges


def test_leg_stops_before_a_closure_the_coordinator_did_not_know_about():
    game = grid_game("blockage")
    s0 = game.initial_state()
    a = _first_max(game, s0)
    e = a.leg_edges[1] if len(a.leg_edges) > 1 else a.leg_edges[0]
    hidden = type(s0)(**{**s0.__dict__, "act": {e: game.base.cond(e)._replace(blocked=True)},
                         "_rep_key": None, "_rep_cost": None})
    n = game.apply(hidden, a)
    assert e not in n.path_edges
    assert n.rep[e].blocked, "reaching the closure reveals it to the coordinator"


def test_actual_and_reported_states_remain_separate():
    game = grid_game("false_congestion")
    s = game.apply(game.initial_state(), _first_max(game, game.initial_state()))
    e = s.plan[0]
    lie = game.apply(s, MinAction(FALSE_CONGESTION, (e,), OVER))
    assert e not in lie.act, "misinformation must not touch the ACTUAL layer"
    assert lie.rep[e].c == min(100, game.base.c[e] + DisruptionParams().false_congestion_raise)
    assert s.rep == {} and s.act == {}, "parent state unchanged (copy-on-write)"


def test_misinformation_changes_coordinator_observation_not_reality():
    game = grid_game("false_congestion")
    s = game.apply(game.initial_state(), _first_max(game, game.initial_state()))
    route = game.analyze(s).options[0].route_edges
    # every route must use one of the two segments entering the destination
    into_target = tuple(e for _, e in game.gg.in_adj[game.target])
    lie = game.apply(s, MinAction(FALSE_CONGESTION, into_target, OVER))
    assert game.evaluate(game.coordinator_view(lie)) < game.evaluate(game.coordinator_view(s))
    assert game.route_cost(lie.act, route) == game.route_cost(s.act, route)
    assert game.route_cost(lie.rep, route) > game.route_cost(s.rep, route)


def test_coordinator_view_uses_reported_information_only():
    game = grid_game("false_safety")
    s = game.initial_state()
    v = game.coordinator_view(s)
    assert v.act is v.rep


def test_safety_affects_route_evaluation():
    W = Weights()
    safe, unsafe, severe = Cond(30, 0, 0, 90), Cond(30, 0, 0, 40), Cond(30, 0, 0, 10)
    assert edge_cost(500, 24, safe, W) < edge_cost(500, 24, unsafe, W) < edge_cost(500, 24, severe, W)
    assert math.isinf(edge_cost(500, 24, severe, Weights(safety_policy="exclude")))
    assert math.isinf(edge_cost(500, 24, Cond(0, 0, 0, 100, True), W))


def test_disruption_effects():
    p = DisruptionParams()
    a = r = Cond(80, 70, 10, 25)
    na, nr = apply_disruption(FALSE_CONGESTION, a, r, p, UNDER)
    assert na == a and nr.c == 20  # actual 80 -> reported 20
    na, nr = apply_disruption(FALSE_SAFETY, a, r, p)
    assert na.s == 25 and nr.s == 90
    na, nr = apply_disruption(BLOCK, a, r, p)
    assert na.blocked and nr.blocked


def test_legal_transitions_alternate_players():
    game = grid_game("combined")
    s = game.initial_state()
    for _ in range(8):
        if game.is_terminal(s):
            break
        acts = game.legal_actions(s)
        assert acts
        if s.player == MAX:
            assert all(isinstance(a, MaxAction) for a in acts)
            a = acts[-1]
            n = game.apply(s, a)
            assert n.player == MIN and n.turn == s.turn + 1
            # the leg is a connected walk starting at the old position
            assert n.path_nodes[: len(s.path_nodes)] == s.path_nodes
            node = s.pos
            for e in a.leg_edges:
                node = game.gg.other_end(e, node)
            assert node == n.pos
        else:
            assert all(isinstance(a, MinAction) for a in acts)
            assert acts[-1].kind == NOOP
            for a in acts:
                n = game.apply(s, a)
                assert n.player == MAX and n.pos == s.pos
                assert n.budget == s.budget - (0 if a.kind == NOOP else 1)
            n = game.apply(s, acts[0])
        s = n


def test_wrong_player_rejected():
    game = grid_game()
    s = game.initial_state()
    with pytest.raises(ValueError):
        game.apply(s, MinAction(NOOP))


def test_budget_exhausted_leaves_only_noop():
    game = grid_game("combined", disruption_budget=0)
    s = game.apply(game.initial_state(), _first_max(game, game.initial_state()))
    assert [a.kind for a in game.legal_actions(s)] == [NOOP]


def test_reaching_destination_is_terminal_and_utility_is_negative_cost():
    game = grid_game("no_disruption")
    s = game.initial_state()
    while not game.is_terminal(s):
        s = game.apply(s, game.legal_actions(s)[0])
    assert game.terminal_reason(s) == "destination"
    assert game.evaluate(s) == pytest.approx(-s.trav_rep)
    assert s.trav_act == pytest.approx(s.trav_rep)  # no misinformation -> estimate = reality
