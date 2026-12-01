"""Assignment 3 - Integrated Emergency Simulation request models.

Kept in their own module so neither the Assignment 2 schemas (``api.py``) nor the standalone
Assignment 3 schemas (``adversarial.py``) change. Note there is deliberately NO source / target
field: in integrated mode both come from the stored Assignment 2 allocation.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.disruption.scenarios import SCENARIOS
from app.schemas.adversarial import A3Algorithm, Policy, WeightsIn

CspAlgorithm = Literal["backtracking", "cbj", "min_conflicts"]


class IntegratedRequest(BaseModel):
    scenario_id: int = Field(ge=1)  # Assignment 2 scenario
    run_id: int | None = Field(None, ge=1)  # None = committed (dispatched) assignments
    incident_code: str = Field(min_length=1, max_length=16)
    units: list[str] | None = None  # restrict to some of the assigned units (default: all)
    algorithms: list[A3Algorithm] = Field(["minimax", "alphabeta", "mcts"], min_length=1)
    disruption_scenario: str = "combined"
    seed: int = Field(1, ge=0, le=1_000_000)
    depth: int = Field(3, ge=1, le=8)
    rollouts: int = Field(200, ge=1, le=5000)
    uct_c: float = Field(0.7, gt=0, le=5)
    policy: Policy = "greedy"
    leg_m: float | None = Field(None, ge=100, le=3000)
    max_branch: int = Field(3, ge=1, le=6)
    n_targets: int = Field(2, ge=1, le=5)
    disruption_budget: int = Field(4, ge=0, le=12)
    time_limit_s: float = Field(60, gt=0, le=600)
    weights: WeightsIn = WeightsIn()
    carry_a2_closures: bool = True
    evaluate_reassignment: bool = True
    reassignment_algorithm: CspAlgorithm = "backtracking"

    @field_validator("disruption_scenario")
    @classmethod
    def _scenario(cls, v: str) -> str:
        if v not in SCENARIOS:
            raise ValueError(f"unknown scenario; choose one of {sorted(SCENARIOS)}")
        return v

    @field_validator("algorithms")
    @classmethod
    def _algs(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class IntegratedRoadsRequest(BaseModel):
    scenario_id: int = Field(ge=1)
    run_id: int | None = Field(None, ge=1)
    incident_code: str = Field(min_length=1, max_length=16)
    unit: str = Field(min_length=1, max_length=32)
    disruption_scenario: str = "combined"
    seed: int = Field(1, ge=0, le=1_000_000)
    carry_a2_closures: bool = True
    limit: int = Field(9000, ge=100, le=20000)
