"""Minimax - genuine recursive depth-first game-tree search.

MAX levels take the maximum, MIN levels the minimum of their children's values; leaves (terminal
states or the depth limit) are scored with the shared evaluation function of the game.
Children are generated in the game's deterministic action order, identical to Alpha-Beta and
MCTS. No pruning and no transposition table: every node of the depth-limited tree is visited.
"""

from __future__ import annotations

from app.search.common import Deadline, SearchResult, SearchStats, SearchTimeout
from app.search.game import MAX, AdversarialGame, GameState

INF = float("inf")


def minimax_decision(game: AdversarialGame, root: GameState, depth: int,
                     time_limit_s: float | None = None) -> SearchResult:
    if depth < 1:
        raise ValueError("depth must be >= 1")
    if game.is_terminal(root):
        raise ValueError("root state is terminal")
    stats = SearchStats("minimax", depth)
    dl = Deadline(time_limit_s)
    g0 = game.analyses

    def value(s: GameState, ply: int) -> float:
        dl.check()
        stats.nodes_visited += 1
        if ply > stats.max_depth:
            stats.max_depth = ply
        if ply == depth or game.is_terminal(s):
            stats.terminal_evals += 1
            return game.evaluate(s)
        actions = game.legal_actions(s)
        stats.nodes_expanded += 1
        stats.children_generated += len(actions)
        if s.player == MAX:
            best = -INF
            for a in actions:
                v = value(game.apply(s, a), ply + 1)
                if v > best:
                    best = v
            return best
        best = INF
        for a in actions:
            v = value(game.apply(s, a), ply + 1)
            if v < best:
                best = v
        return best

    try:
        stats.nodes_visited += 1
        actions = game.legal_actions(root)
        stats.nodes_expanded += 1
        stats.children_generated += len(actions)
        maximize = root.player == MAX
        best_a, best_v = None, (-INF if maximize else INF)
        rows = []
        for a in actions:
            v = value(game.apply(root, a), 1)
            rows.append({"action": a.key, "kind": a.kind, "value": v, "bound": None})
            if (v > best_v) if maximize else (v < best_v):
                best_a, best_v = a, v
        completed, note = True, ""
    except SearchTimeout:
        best_a, best_v, rows, completed = None, float("nan"), [], False
        note = f"time limit {time_limit_s}s exceeded - search incomplete"
    stats.runtime_ms = dl.elapsed_ms()
    stats.graph_searches = game.analyses - g0
    return SearchResult(best_a, best_v, stats, rows, completed, note)
