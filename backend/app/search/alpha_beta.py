"""Alpha-Beta pruning - the same tree, action order and evaluation as ``minimax``.

alpha = best value MAX can already guarantee on the current path, beta = best value MIN can
guarantee. A MAX node stops expanding children once its value >= beta, a MIN node once its
value <= alpha; the children that are skipped are counted in ``pruned_branches`` (real counts,
never estimated). The root keeps the first action whose value is strictly best, exactly like
Minimax, so both return the same minimax value and the same action.
An optional ``tracer`` (app.search.trace.TreeTrace) records the tree for visualisation only;
skipped children are recorded as pruned nodes (never applied or searched).
"""

from __future__ import annotations

from app.search.common import Deadline, SearchResult, SearchStats, SearchTimeout
from app.search.game import MAX, MIN, AdversarialGame, GameState

INF = float("inf")


def alphabeta_decision(game: AdversarialGame, root: GameState, depth: int,
                       time_limit_s: float | None = None, tracer=None) -> SearchResult:
    if depth < 1:
        raise ValueError("depth must be >= 1")
    if game.is_terminal(root):
        raise ValueError("root state is terminal")
    stats = SearchStats("alphabeta", depth)
    dl = Deadline(time_limit_s)
    g0 = game.analyses
    tr = tracer

    def pruned(nid, ply, s, rest) -> list:
        other = MIN if s.player == MAX else MAX
        return [tr.node(nid, ply + 1, other, a) for a in rest]

    def value(s: GameState, ply: int, alpha: float, beta: float, nid: int | None) -> float:
        dl.check()
        stats.nodes_visited += 1
        if tr:
            tr.ev("visit", nid, alpha, beta)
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
        if s.player == MAX:
            v = -INF
            for i, a in enumerate(actions):
                cs = game.apply(s, a)
                cid = tr.node(nid, ply + 1, cs.player, a) if tr else None
                v = max(v, value(cs, ply + 1, alpha, beta, cid))
                if tr:
                    tr.ev("backup", nid, v, cid)
                if v >= beta:
                    stats.cutoffs += 1
                    stats.pruned_branches += len(actions) - i - 1
                    if tr:
                        tr.ev("cut", nid, v, pruned(nid, ply, s, actions[i + 1:]))
                    return v
                alpha = max(alpha, v)
                if tr:
                    tr.ev("alpha", nid, v, alpha)
            if tr:
                tr.ev("done", nid, v)
            return v
        v = INF
        for i, a in enumerate(actions):
            cs = game.apply(s, a)
            cid = tr.node(nid, ply + 1, cs.player, a) if tr else None
            v = min(v, value(cs, ply + 1, alpha, beta, cid))
            if tr:
                tr.ev("backup", nid, v, cid)
            if v <= alpha:
                stats.cutoffs += 1
                stats.pruned_branches += len(actions) - i - 1
                if tr:
                    tr.ev("cut", nid, v, pruned(nid, ply, s, actions[i + 1:]))
                return v
            beta = min(beta, v)
            if tr:
                tr.ev("beta", nid, v, beta)
        if tr:
            tr.ev("done", nid, v)
        return v

    try:
        stats.nodes_visited += 1
        rid = tr.node(None, 0, root.player) if tr else None
        actions = game.legal_actions(root)
        stats.nodes_expanded += 1
        stats.children_generated += len(actions)
        maximize = root.player == MAX
        alpha, beta = -INF, INF
        if tr:
            tr.ev("visit", rid, alpha, beta)
        best_a, best_v, best_c = None, (-INF if maximize else INF), None
        rows = []
        for a in actions:
            cs = game.apply(root, a)
            cid = tr.node(rid, 1, cs.player, a) if tr else None
            v = value(cs, 1, alpha, beta, cid)
            better = (v > best_v) if maximize else (v < best_v)
            # with a narrowed window a non-improving child only returns a bound
            rows.append({"action": a.key, "kind": a.kind, "value": v,
                         "bound": None if better or best_a is None else ("<=" if maximize else ">=")})
            if better:
                best_a, best_v, best_c = a, v, cid
                if maximize:
                    alpha = max(alpha, v)
                else:
                    beta = min(beta, v)
            if tr:
                tr.ev("backup", rid, best_v, cid)
                if better:
                    tr.ev("alpha" if maximize else "beta", rid, best_v, alpha if maximize else beta)
        if tr:
            tr.ev("decide", rid, best_c, best_v)
        completed, note = True, ""
    except SearchTimeout:
        best_a, best_v, rows, completed = None, float("nan"), [], False
        note = f"time limit {time_limit_s}s exceeded - search incomplete"
    stats.runtime_ms = dl.elapsed_ms()
    stats.graph_searches = game.analyses - g0
    return SearchResult(best_a, best_v, stats, rows, completed, note)
