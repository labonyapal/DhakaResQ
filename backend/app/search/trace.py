"""Optional search-tree recorder used only for visualisation (Search lab "Search tree" card).

A ``TreeTrace`` is passed to a search function as ``tracer``. The search then records every
game-tree node it creates and every step it takes (visit, leaf evaluation, back-up, alpha/beta
update, cut-off, pruned children; for MCTS: selection, expansion, simulation, backpropagation).
Recording never changes the search: with ``tracer=None`` (the default) nothing is recorded.

The service never measures a traced run. It replays the measured search a second time with the
same seed and a tracer, and checks that the traced run selects the same action and value.

Event formats (lists, JSON-friendly; non-finite floats become null in the API):
  Minimax / Alpha-Beta
    ["visit", node, alpha, beta]      node entered (alpha/beta are null for Minimax)
    ["leaf", node, value]             depth limit or terminal state: evaluate()
    ["backup", node, value, child]    node's running value after child returned
    ["alpha", node, value, alpha]     MAX node raised alpha
    ["beta", node, value, beta]       MIN node lowered beta
    ["cut", node, value, [pruned]]    cut-off; listed children were never searched
    ["done", node, value]             node finished
    ["decide", root, child, value]    root decision
  MCTS
    ["select", [path]]                selection path from the root (UCT)
    ["expand", node]                  one new node added to the tree
    ["sim", steps, utility, reward, [[player, kind], ...]]  rollout moves (not stored in the tree)
    ["back", [path], utility, reward] backpropagation along the path
    ["decide", root, child, value]    most-visited root child
"""

from __future__ import annotations

import math


def _f(x: float | None) -> float | None:
    if x is None or not math.isfinite(x):
        return None
    return round(x, 4)


class TreeTrace:
    def __init__(self, max_nodes: int = 3000, max_events: int = 20000):
        self.max_nodes, self.max_events = max_nodes, max_events
        self.nodes: list[dict] = []
        self.events: list[list] = []
        self.truncated = False

    def node(self, parent: int | None, ply: int, player: str, action=None) -> int | None:
        """Register a tree node; returns its id, or None once the trace is full."""
        if self.truncated:
            return None
        if len(self.nodes) >= self.max_nodes:
            self.truncated = True
            return None
        return self._add(parent, ply, player, action)

    def _add(self, parent, ply, player, action) -> int:
        nid = len(self.nodes)
        self.nodes.append({"id": nid, "parent": parent, "ply": ply, "player": player,
                           "key": action.key if action is not None else None,
                           "kind": action.kind if action is not None else None})
        return nid

    def ev(self, *event) -> None:
        if self.truncated:
            return
        if len(self.events) >= self.max_events:
            self.truncated = True
            return
        self.events.append([_f(v) if isinstance(v, float) else v for v in event])

    def as_dict(self) -> dict:
        return {"nodes": self.nodes, "events": self.events, "truncated": self.truncated}
