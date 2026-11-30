"""Relational entities (§12): ResourceBase, Scenario, Resource, Incident, RoadCondition,
ExperimentRun, Assignment, EventLog."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ResourceBase(Base):
    __tablename__ = "resource_bases"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # HSP-01, FST-03, RSC-02
    kind: Mapped[str] = mapped_column(String(20), index=True)  # hospital|fire_station|rescue_base
    name: Mapped[str] = mapped_column(String(200))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    node_id: Mapped[int] = mapped_column(Integer)  # snapped road-graph vertex
    source: Mapped[str] = mapped_column(String(20))  # OSM | SIMULATED
    osm_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    scale: Mapped[str] = mapped_column(String(10))
    seed: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    incidents: Mapped[list[Incident]] = relationship(back_populates="scenario",
                                                     cascade="all, delete-orphan")
    resources: Mapped[list[Resource]] = relationship(back_populates="scenario",
                                                     cascade="all, delete-orphan")
    road_conditions: Mapped[list[RoadCondition]] = relationship(cascade="all, delete-orphan")
    runs: Mapped[list[ExperimentRun]] = relationship(cascade="all, delete-orphan")
    events: Mapped[list[EventLog]] = relationship(cascade="all, delete-orphan")


class Resource(Base):
    __tablename__ = "resources"
    __table_args__ = (UniqueConstraint("scenario_id", "code"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"),
                                             index=True)
    code: Mapped[str] = mapped_column(String(32))  # AMB-HSP03-1
    rtype: Mapped[str] = mapped_column(String(12), index=True)
    base_id: Mapped[str] = mapped_column(ForeignKey("resource_bases.id"))
    capabilities: Mapped[list] = mapped_column(JSON, default=list)
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    team_size: Mapped[int] = mapped_column(Integer, default=0)
    state: Mapped[str] = mapped_column(String(16), default="available")
    initial_state: Mapped[str] = mapped_column(String(16), default="available")
    cost_base: Mapped[float] = mapped_column(Float, default=10.0)
    cost_per_km: Mapped[float] = mapped_column(Float, default=1.0)
    scenario: Mapped[Scenario] = relationship(back_populates="resources")
    base: Mapped[ResourceBase] = relationship()


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (UniqueConstraint("scenario_id", "code"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"),
                                             index=True)
    code: Mapped[str] = mapped_column(String(16))  # INC-0001
    category: Mapped[str] = mapped_column(String(20), index=True)
    severity: Mapped[int] = mapped_column(Integer, default=1)
    priority: Mapped[str] = mapped_column(String(20), index=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    node_id: Mapped[int] = mapped_column(Integer)
    location_label: Mapped[str] = mapped_column(String(160), default="")
    reported_minute: Mapped[float] = mapped_column(Float, default=0.0)  # simulation clock
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    requirements: Mapped[list] = mapped_column(JSON)
    service_minutes: Mapped[float] = mapped_column(Float, default=30.0)
    notes: Mapped[str] = mapped_column(Text, default="")
    scenario: Mapped[Scenario] = relationship(back_populates="incidents")


class RoadCondition(Base):
    __tablename__ = "road_conditions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"),
                                             index=True)
    kind: Mapped[str] = mapped_column(String(16))  # closure | waterlogging | congestion
    edge_ids: Mapped[list] = mapped_column(JSON, default=list)
    factor: Mapped[float] = mapped_column(Float, default=1.0)
    center_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    center_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    radius_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    label: Mapped[str] = mapped_column(String(160), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ExperimentRun(Base):
    __tablename__ = "experiment_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"),
                                             index=True)
    batch_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    algorithm: Mapped[str] = mapped_column(String(20), index=True)
    seed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    params: Mapped[dict] = mapped_column(JSON)
    feasible: Mapped[bool] = mapped_column(Boolean, default=False)
    violations: Mapped[list] = mapped_column(JSON, default=list)
    ac3: Mapped[dict] = mapped_column(JSON)
    solver_stats: Mapped[dict] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
    timings: Mapped[dict] = mapped_column(JSON)
    environment: Mapped[dict] = mapped_column(JSON)
    committed: Mapped[bool] = mapped_column(Boolean, default=False)
    assignments: Mapped[list[Assignment]] = relationship(cascade="all, delete-orphan",
                                                         order_by="Assignment.rank")


class Assignment(Base):
    __tablename__ = "assignments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("experiment_runs.id", ondelete="CASCADE"),
                                        index=True)
    slot_id: Mapped[str] = mapped_column(String(40))
    incident_code: Mapped[str] = mapped_column(String(16), index=True)
    resource_type: Mapped[str] = mapped_column(String(12))
    priority: Mapped[str] = mapped_column(String(20))
    rank: Mapped[int] = mapped_column(Integer)
    resource_codes: Mapped[list] = mapped_column(JSON, default=list)  # [] = UNASSIGNED
    status: Mapped[str] = mapped_column(String(12))  # assigned | unassigned
    travel_minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    domain_size_initial: Mapped[int] = mapped_column(Integer, default=0)
    domain_size_after_ac3: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="")


class EventLog(Base):
    __tablename__ = "event_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scenario_id: Mapped[int] = mapped_column(ForeignKey("scenarios.id", ondelete="CASCADE"),
                                             index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[str] = mapped_column(String(24))
    message: Mapped[str] = mapped_column(Text)
