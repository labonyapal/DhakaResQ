"""Single entry point used by episodes, the API and the benchmark generator."""

from __future__ import annotations

from dataclasses import dataclass

from app.search.alpha_beta import alphabeta_decision
from app.search.common import SearchResult
from app.search.game import AdversarialGame, GameState
from app.search.mcts import mcts_decision
from app.search.minimax import minimax_decision

ALGORITHMS = ("minimax", "alphabeta", "mcts")
ALGORITHM_LABEL = {"minimax": "Minimax", "alphabeta": "Alpha-Beta pruning",
                   "mcts": "Monte Carlo Tree Search"}


@dataclass(frozen=True)
class SearchConfig:
    depth: int = 3  # plies (MAX and MIN moves) below the decision
    rollouts: int = 200  # MCTS budget
    uct_c: float = 0.7
    greedy_p: float = 0.75
    time_limit_s: float | None = 60.0

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def run_search(algorithm: str, game: AdversarialGame, state: GameState, cfg: SearchConfig,
               seed: int = 0, tracer=None) -> SearchResult:
    if algorithm == "minimax":
        return minimax_decision(game, state, cfg.depth, cfg.time_limit_s, tracer=tracer)
    if algorithm == "alphabeta":
        return alphabeta_decision(game, state, cfg.depth, cfg.time_limit_s, tracer=tracer)
    if algorithm == "mcts":
        return mcts_decision(game, state, cfg.rollouts, cfg.depth, seed=seed, uct_c=cfg.uct_c,
                             greedy_p=cfg.greedy_p, time_limit_s=cfg.time_limit_s, tracer=tracer)
    raise ValueError(f"unknown algorithm {algorithm!r}")
