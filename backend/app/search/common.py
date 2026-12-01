"""Shared result/statistics containers and the time-limit guard for the adversarial searches."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field


class SearchTimeout(Exception):
    """Raised when a search exceeds its wall-clock limit (recorded, never hidden)."""


@dataclass
class SearchStats:
    algorithm: str
    depth_limit: int
    nodes_visited: int = 0  # game-tree nodes reached by the search (incl. leaves)
    nodes_expanded: int = 0  # nodes whose legal actions were generated and children created
    terminal_evals: int = 0  # leaf evaluations (terminal state or depth cut-off)
    max_depth: int = 0  # deepest ply reached below the root
    runtime_ms: float = 0.0
    children_generated: int = 0  # child branches available at expanded nodes
    # Alpha-Beta
    pruned_branches: int = 0  # child subtrees skipped because of an alpha/beta cut-off
    cutoffs: int = 0
    # MCTS
    rollouts: int = 0
    rollout_steps: int = 0
    selections: int = 0
    expansions: int = 0
    backpropagations: int = 0
    uct_c: float | None = None
    # graph searches used by the game model (A* cost-to-go / options), cache misses only
    graph_searches: int = 0

    @property
    def pruning_pct(self) -> float | None:
        """Share of generated child branches that alpha/beta cut-offs made unnecessary."""
        if self.algorithm != "alphabeta" or self.children_generated == 0:
            return None
        return 100.0 * self.pruned_branches / self.children_generated

    def as_dict(self) -> dict:
        d = asdict(self)
        d["pruning_pct"] = None if self.pruning_pct is None else round(self.pruning_pct, 2)
        d["runtime_ms"] = round(self.runtime_ms, 2)
        return d


@dataclass
class SearchResult:
    action: object | None
    value: float  # evaluated (estimated) utility of the chosen action for MAX
    stats: SearchStats
    root: list[dict] = field(default_factory=list)  # per root action: value / visits ...
    completed: bool = True
    note: str = ""


class Deadline:
    def __init__(self, seconds: float | None):
        self.t0 = time.perf_counter()
        self.limit = None if seconds is None else self.t0 + seconds
        self._n = 0

    def check(self) -> None:
        if self.limit is None:
            return
        self._n += 1
        if self._n & 15 == 0 and time.perf_counter() > self.limit:
            raise SearchTimeout()

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000.0
