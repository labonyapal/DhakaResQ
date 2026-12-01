"""Alpha-Beta pruning - the same tree, action order and evaluation as ``minimax``.

alpha = best value MAX can already guarantee on the current path, beta = best value MIN can
guarantee. A MAX node stops expanding children once its value >= beta, a MIN node once its
value <= alpha; the children that are skipped are counted in ``pruned_branches`` (real counts,
never estimated). The root keeps the first action whose value is strictly best, exactly like
Minimax, so both return the same minimax value and the same action.
"""

from __future__ import annotations

from app.search.common import Deadline, SearchResult, SearchStats, SearchTimeout
from app.search.game import MAX, AdversarialGame, GameState

INF = float("inf")


def alphabeta_decision(game: AdversarialGame, root: GameState, depth: int,
                       time_limit_s: float | None = None) -> SearchResult:
    if depth < 1:
        raise ValueError("depth must be >= 1")
    if game.is_terminal(root):
        raise ValueError("root state is terminal")
    stats = SearchStats("alphabeta", depth)
    dl = Deadline(time_limit_s)
    g0 = game.analyses

    def value(s: GameState, ply: int, alpha: float, beta: float) -> float:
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
            v = -INF
            for i, a in enumerate(actions):
                v = max(v, value(game.apply(s, a), ply + 1, alpha, beta))
                if v >= beta:
                    stats.cutoffs += 1
                    stats.pruned_branches += len(actions) - i - 1
                    return v
                alpha = max(alpha, v)
            return v
        v = INF
        for i, a in enumerate(actions):
            v = min(v, value(game.apply(s, a), ply + 1, alpha, beta))
            if v <= alpha:
                stats.cutoffs += 1
                stats.pruned_branches += len(actions) - i - 1
                return v
            beta = min(beta, v)
        return v

    try:
        stats.nodes_visited += 1
        actions = game.legal_actions(root)
        stats.nodes_expanded += 1
        stats.children_generated += len(actions)
        maximize = root.player == MAX
        alpha, beta = -INF, INF
        best_a, best_v = None, (-INF if maximize else INF)
        rows = []
        for a in actions:
            v = value(game.apply(root, a), 1, alpha, beta)
            better = (v > best_v) if maximize else (v < best_v)
            # with a narrowed window a non-improving child only returns a bound
            rows.append({"action": a.key, "kind": a.kind, "value": v,
                         "bound": None if better or best_a is None else ("<=" if maximize else ">=")})
            if better:
                best_a, best_v = a, v
                if maximize:
                    alpha = max(alpha, v)
                else:
                    beta = min(beta, v)
        completed, note = True, ""
    except SearchTimeout:
        best_a, best_v, rows, completed = None, float("nan"), [], False
        note = f"time limit {time_limit_s}s exceeded - search incomplete"
    stats.runtime_ms = dl.elapsed_ms()
    stats.graph_searches = game.analyses - g0
    return SearchResult(best_a, best_v, stats, rows, completed, note)
