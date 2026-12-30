"""Monte Carlo Tree Search (UCT) for the two-player routing game.

Each iteration performs the four standard phases:

1. Selection       - from the root, while the node is fully expanded and non-terminal, descend to
                     the child maximising UCT from the point of view of the player to move at the
                     node:  Q_child + C * sqrt(ln N_node / N_child), where Q is the mean reward
                     *for that player* (MAX nodes use r, MIN nodes use 1 - r).
2. Expansion       - add ONE untried legal action of the selected node (seeded random choice).
3. Simulation      - a rollout that simulates BOTH agents until a terminal state or the horizon:
                     the simulated coordinator plays its best-estimated segment with probability
                     ``greedy_p`` (else a random legal one); the simulated Disruption Agent picks a
                     random legal action. The end state is scored with the SAME evaluation
                     function used by Minimax / Alpha-Beta.
4. Backpropagation - the reward is added to every node on the selected path; each node stores
                     the reward from the perspective of the player who made the move into it.

Reward for MAX: r = min(1, h_root / cost_from_root) in (0, 1], where cost_from_root is the
estimated cost incurred after the root (driven part + cost-to-go) and h_root the root's
estimated cost-to-go; infeasible outcomes give r ~ 0. MIN's reward is 1 - r.

The final decision is the root child with the MOST VISITS (robust child; ties -> higher mean),
i.e. it is based on accumulated simulation statistics, never on the last rollout.
An optional ``tracer`` (app.search.trace.TreeTrace) records the tree for visualisation only.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from app.search.common import Deadline, SearchResult, SearchStats, SearchTimeout
from app.search.game import MAX, Action, AdversarialGame, GameState


@dataclass(eq=False)
class Node:
    state: GameState
    parent: "Node | None"
    action: Action | None
    depth: int
    untried: list[Action] | None = None
    children: list["Node"] = field(default_factory=list)
    visits: int = 0
    reward_sum: float = 0.0  # from the perspective of the player who moved INTO this node
    utility_sum: float = 0.0  # raw MAX utility of the rollouts through this node
    terminal: bool = False
    tid: int | None = None  # node id in an optional visualisation trace


def mcts_decision(game: AdversarialGame, root_state: GameState, rollouts: int, depth: int,
                  seed: int = 0, uct_c: float = 0.7, greedy_p: float = 0.75,
                  time_limit_s: float | None = None, tracer=None) -> SearchResult:
    if rollouts < 1 or depth < 1:
        raise ValueError("rollouts and depth must be >= 1")
    if game.is_terminal(root_state):
        raise ValueError("root state is terminal")
    rng = random.Random(seed)
    stats = SearchStats("mcts", depth, uct_c=uct_c)
    dl = Deadline(time_limit_s)
    g0 = game.analyses
    root_trav = root_state.trav_rep
    h_root = max(1e-9, -game.evaluate(root_state) - root_trav)

    def reward(u: float) -> float:
        cost = -u - root_trav
        return 1.0 if cost <= h_root else h_root / cost

    tr = tracer
    root = Node(root_state, None, None, 0)
    if tr:
        root.tid = tr.node(None, 0, root_state.player)
    root.untried = list(game.legal_actions(root_state))
    root_order = [a.key for a in root.untried]
    stats.nodes_expanded = 1  # the root

    def uct_pick(node: Node) -> Node:
        ln_n = math.log(node.visits)
        best, best_s = None, -math.inf
        for ch in node.children:  # children are in creation order -> deterministic ties
            q = ch.reward_sum / ch.visits
            s = q + uct_c * math.sqrt(ln_n / ch.visits)
            if s > best_s:
                best, best_s = ch, s
        return best

    completed, note = True, ""
    try:
        for _ in range(rollouts):
            dl.check()
            # 1. Selection
            node = root
            path = [root]
            stats.selections += 1
            while (not node.terminal and node.depth < depth and node.untried is not None
                   and not node.untried and node.children):
                node = uct_pick(node)
                path.append(node)
            stats.nodes_visited += len(path)
            if tr:
                tr.ev("select", [n.tid for n in path])
            # 2. Expansion
            if not node.terminal and node.depth < depth and node.untried:
                a = node.untried.pop(rng.randrange(len(node.untried)))
                cs = game.apply(node.state, a)
                child = Node(cs, node, a, node.depth + 1)
                child.terminal = game.is_terminal(cs)
                if not child.terminal and child.depth < depth:
                    child.untried = list(game.legal_actions(cs))
                if tr:
                    child.tid = tr.node(node.tid, child.depth, cs.player, a)
                    tr.ev("expand", child.tid)
                node.children.append(child)
                node = child
                path.append(node)
                stats.expansions += 1
                stats.nodes_expanded += 1
                stats.nodes_visited += 1
            # 3. Simulation (rollout) - both agents simulated up to the horizon
            s, ply = node.state, node.depth
            sim_moves = [] if tr else None
            while ply < depth and not game.is_terminal(s):
                acts = game.legal_actions(s)
                if s.player == MAX and rng.random() < greedy_p:
                    a = acts[0]  # simulated coordinator: best estimated segment
                else:
                    a = acts[rng.randrange(len(acts))]
                if sim_moves is not None:
                    sim_moves.append([s.player, a.kind])
                s = game.apply(s, a)
                ply += 1
                stats.rollout_steps += 1
            u = game.evaluate(s)
            r = reward(u)
            stats.rollouts += 1
            stats.terminal_evals += 1
            stats.max_depth = max(stats.max_depth, ply)
            if tr:
                tr.ev("sim", ply - node.depth, u, r, sim_moves)
            # 4. Backpropagation
            for n in path:
                n.visits += 1
                n.utility_sum += u
                mover = n.parent.state.player if n.parent is not None else None
                n.reward_sum += r if mover == MAX else (1.0 - r)
            stats.backpropagations += 1
            if tr:
                tr.ev("back", [n.tid for n in path], u, r)
    except SearchTimeout:
        completed = False
        note = f"time limit {time_limit_s}s reached after {stats.rollouts} rollouts"

    stats.runtime_ms = dl.elapsed_ms()
    stats.graph_searches = game.analyses - g0
    rows = []
    for ch in root.children:
        rows.append({"action": ch.action.key, "kind": ch.action.kind, "visits": ch.visits,
                     "mean_reward": ch.reward_sum / ch.visits if ch.visits else None,
                     "mean_utility": ch.utility_sum / ch.visits if ch.visits else None})
    rows.sort(key=lambda r: root_order.index(r["action"]))
    if not root.children:
        return SearchResult(None, float("nan"), stats, rows, False, note or "no rollouts")
    best = max(root.children, key=lambda ch: (ch.visits, ch.reward_sum / ch.visits,
                                              -root_order.index(ch.action.key)))
    if tr:
        tr.ev("decide", root.tid, best.tid, best.utility_sum / best.visits)
    return SearchResult(best.action, best.utility_sum / best.visits, stats, rows, completed, note)
