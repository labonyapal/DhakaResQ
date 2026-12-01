"""Pydantic request/response models (validated by FastAPI, documented in OpenAPI)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Priority = Literal["super_emergency", "emergency", "less_urgent"]
Category = Literal["medical", "fire", "road_accident", "flood", "manhole", "earthquake"]
RType = Literal["ambulance", "fire", "rescue"]
ResourceState = Literal["available", "assigned", "en_route", "on_scene", "returning", "unavailable"]
IncidentStatus = Literal["open", "allocated", "partial", "unallocated", "closed"]
Algorithm = Literal["backtracking", "cbj", "min_conflicts"]

DHAKA_LAT = (23.69, 23.90)
DHAKA_LON = (90.33, 90.50)


class Requirement(BaseModel):
    type: RType
    count: int = Field(1, ge=1, le=6)
    capabilities: list[str] = []
    persons: int = Field(0, ge=0, le=40)
    min_capacity: int = Field(1, ge=1, le=4)
    allow_joint: bool = True


class IncidentCreate(BaseModel):
    category: Category
    severity: int = Field(2, ge=1, le=3)
    priority: Priority | None = None  # default derived from the category profile
    lat: float = Field(..., ge=DHAKA_LAT[0], le=DHAKA_LAT[1])
    lon: float = Field(..., ge=DHAKA_LON[0], le=DHAKA_LON[1])
    reported_minute: float = Field(0.0, ge=0, le=1440)
    requirements: list[Requirement] | None = None  # default from the category profile
    notes: str = ""


class IncidentUpdate(BaseModel):
    severity: int | None = Field(None, ge=1, le=3)
    priority: Priority | None = None
    status: IncidentStatus | None = None
    reported_minute: float | None = Field(None, ge=0, le=1440)
    requirements: list[Requirement] | None = None
    notes: str | None = None


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    scenario_id: int
    code: str
    category: str
    severity: int
    priority: str
    lat: float
    lon: float
    node_id: int
    location_label: str
    reported_minute: float
    created_at: datetime
    status: str
    requirements: list[dict]
    service_minutes: float
    notes: str


class ResourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    scenario_id: int
    code: str
    rtype: str
    base_id: str
    capabilities: list[str]
    capacity: int
    team_size: int
    state: str
    initial_state: str
    cost_base: float
    cost_per_km: float
    # incidents this unit is committed to (from committed runs); empty while available
    assigned_incidents: list[str] = []


class ResourceUpdate(BaseModel):
    state: ResourceState | None = None
    capabilities: list[str] | None = None
    capacity: int | None = Field(None, ge=1, le=4)
    team_size: int | None = None

    @field_validator("team_size")
    @classmethod
    def _team(cls, v: int | None) -> int | None:
        if v is not None and v not in (5, 10):
            raise ValueError("team_size must be 5 or 10")
        return v


class BaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    kind: str
    name: str
    lat: float
    lon: float
    node_id: int
    source: str
    osm_ref: str | None


class GenerateRequest(BaseModel):
    scale: Literal["small", "medium", "large"] = "small"
    seed: int = Field(42, ge=0, le=2**31 - 1)
    incident_count: int | None = Field(None, ge=1, le=300)
    supply_level: Literal["scarce", "normal", "ample"] = "normal"
    road_level: Literal["none", "light", "heavy"] = "light"
    arrival_span_minutes: float | None = Field(None, ge=0, le=720)
    budget: float | None = Field(None, gt=0)
    name: str | None = Field(None, max_length=120)

    @field_validator("incident_count")
    @classmethod
    def _range(cls, v, info):
        scale = info.data.get("scale")
        bounds = {"small": (20, 30), "medium": (80, 120), "large": (250, 300)}
        if v is not None and scale in bounds and not bounds[scale][0] <= v <= bounds[scale][1]:
            raise ValueError(f"{scale} scenarios need {bounds[scale][0]}–{bounds[scale][1]} incidents")
        return v


class LoadRequest(BaseModel):
    filename: str


class SolveRequest(BaseModel):
    algorithm: Algorithm
    seed: int = Field(42, ge=0)
    time_limit_s: float | None = Field(None, gt=0, le=120)
    node_limit: int | None = Field(None, ge=100, le=5_000_000)
    max_iterations: int | None = Field(None, ge=10, le=1_000_000)
    max_restarts: int | None = Field(None, ge=0, le=100)


class CompareRequest(BaseModel):
    seeds: list[int] = Field(default_factory=lambda: [1, 2, 3], min_length=1, max_length=20)
    algorithms: list[Algorithm] | None = None
    time_limit_s: float | None = Field(None, gt=0, le=120)
    node_limit: int | None = Field(None, ge=100, le=5_000_000)
    max_iterations: int | None = Field(None, ge=10, le=1_000_000)
    max_restarts: int | None = Field(None, ge=0, le=100)


class RouteRequest(BaseModel):
    unit_code: str | None = None
    incident_code: str | None = None
    from_lat: float | None = None
    from_lon: float | None = None
    to_lat: float | None = None
    to_lon: float | None = None


class RoadConditionToggle(BaseModel):
    active: bool
