"""Assignment 3 request models (separate from the Assignment 2 schemas in ``api.py``)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.disruption.scenarios import SCENARIOS

A3Algorithm = Literal["minimax", "alphabeta", "mcts"]
Policy = Literal["greedy", "random"]


class LatLon(BaseModel):
    lat: float = Field(ge=23.69, le=23.90)
    lon: float = Field(ge=90.33, le=90.50)


class WeightsIn(BaseModel):
    distance: float = Field(1.0, ge=0, le=20)
    congestion: float = Field(1.0, ge=0, le=20)
    waterlogging: float = Field(1.5, ge=0, le=20)
    damage: float = Field(1.0, ge=0, le=20)
    safety: float = Field(1.0, ge=0, le=20)
    time: float = Field(0.5, ge=0, le=20)
    severe_safety_threshold: int = Field(25, ge=0, le=100)
    severe_safety_penalty: float = Field(4.0, ge=0, le=100)
    safety_policy: Literal["penalty", "exclude"] = "penalty"


class GameIn(BaseModel):
    graph: str = "full"
    scenario: str = "combined"
    seed: int = Field(1, ge=0, le=1_000_000)
    source: LatLon | None = None
    target: LatLon | None = None
    leg_m: float | None = Field(None, ge=100, le=3000)
    max_branch: int = Field(3, ge=1, le=6)
    n_targets: int = Field(2, ge=1, le=5)
    disruption_budget: int = Field(4, ge=0, le=12)
    weights: WeightsIn = WeightsIn()

    @field_validator("scenario")
    @classmethod
    def _scenario(cls, v: str) -> str:
        if v not in SCENARIOS:
            raise ValueError(f"unknown scenario; choose one of {sorted(SCENARIOS)}")
        return v


class EpisodeRequest(GameIn):
    algorithm: A3Algorithm = "alphabeta"
    depth: int = Field(4, ge=1, le=8)
    rollouts: int = Field(200, ge=1, le=5000)
    uct_c: float = Field(0.7, gt=0, le=5)
    policy: Policy = "greedy"
    time_limit_s: float = Field(60, gt=0, le=600)
    with_baseline: bool = True


class DecisionRequest(GameIn):
    depth: int = Field(4, ge=1, le=8)
    algorithms: list[A3Algorithm] = ["minimax", "alphabeta", "mcts"]
    mcts_budgets: list[int] = Field([50, 100, 200], min_length=1, max_length=8)
    mcts_seeds: list[int] = Field([1, 2, 3], min_length=1, max_length=10)
    uct_c: float = Field(0.7, gt=0, le=5)
    time_limit_s: float = Field(60, gt=0, le=600)

    @field_validator("mcts_budgets")
    @classmethod
    def _budgets(cls, v: list[int]) -> list[int]:
        if any(b < 1 or b > 5000 for b in v):
            raise ValueError("MCTS budgets must be between 1 and 5000 rollouts")
        return sorted(set(v))


class SnapRequest(BaseModel):
    graph: str = "full"
    lat: float
    lon: float
