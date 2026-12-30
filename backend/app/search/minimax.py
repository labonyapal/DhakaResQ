"""Minimax - genuine recursive depth-first game-tree search.

MAX levels take the maximum, MIN levels the minimum of their children's values; leaves (terminal
states or the depth limit) are scored with the shared evaluation function of the game.
Children are generated in the game's deterministic action order, identical to Alpha-Beta and
MCTS. No pruning and no transposition table: every node of the depth-limited tree is visited.
An optional ``tracer`` (app.search.trace.TreeTrace) records the tree for visualisation only.
"""

from __future__ import annotations

from app.search.common import Deadline, SearchResult, SearchStats, SearchTimeout
from app.search.game import MAX, AdversarialGame, GameState

INF = float("inf")


def minimax_decision(game: AdversarialGame, root: GameState, depth: int,
                     time_limit_s: float | None = None, tracer=None) -> SearchResult:
    if depth < 1:
        raise ValueError("depth must be >= 1")
    if game.is_terminal(root):
        raise ValueError("root state is terminal")
    stats = SearchStats("minimax", depth)
    dl = Deadline(time_limit_s)
    g0 = game.analyses
    tr = tracer

    def value(s: GameState, ply: int, nid: int | None) -> float:
        dl.check()
        stats.nodes_visited += 1
        if tr:
            tr.ev("visit", nid, None, None)
        if ply > stats.max_depth:
            stats.max_depth = ply
        if ply == depth or game.is_terminal(s):
            stats.terminal_evals += 1
            v = game.evaluate(s)
            if tr:
                tr.ev("leaf", nid, v)
            return v
        actions = game.legal_actions(s)
        stats.nodes_expanded += 1
        stats.children_generated += len(actions)
        best = -INF if s.player == MAX else INF
        for a in actions:
            cs = game.apply(s, a)
            cid = tr.node(nid, ply + 1, cs.player, a) if tr else None
            v = value(cs, ply + 1, cid)
            if (v > best) if s.player == MAX else (v < best):
                best = v
            if tr:
                tr.ev("backup", nid, best, cid)
        if tr:
            tr.ev("done", nid, best)
        return best

    try:
        stats.nodes_visited += 1
        rid = tr.node(None, 0, root.player) if tr else None
        if tr:
            tr.ev("visit", rid, None, None)
        actions = game.legal_actions(root)
        stats.nodes_expanded += 1
        stats.children_generated += len(actions)
        maximize = root.player == MAX
        best_a, best_v, best_c = None, (-INF if maximize else INF), None
        rows = []
        for a in actions:
            cs = game.apply(root, a)
            cid = tr.node(rid, 1, cs.player, a) if tr else None
            v = value(cs, 1, cid)
            rows.append({"action": a.key, "kind": a.kind, "value": v, "bound": None})
            if (v > best_v) if maximize else (v < best_v):
                best_a, best_v, best_c = a, v, cid
            if tr:
                tr.ev("backup", rid, best_v, cid)
        if tr:
            tr.ev("decide", rid, best_c, best_v)
        completed, note = True, ""
    except SearchTimeout:
        best_a, best_v, rows, completed = None, float("nan"), [], False
        note = f"time limit {time_limit_s}s exceeded - search incomplete"
    stats.runtime_ms = dl.elapsed_ms()
    stats.graph_searches = game.analyses - g0
    return SearchResult(best_a, best_v, stats, rows, completed, note)
