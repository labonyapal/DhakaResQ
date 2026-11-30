"""Incident CRUD/queue and resource inventory."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.entities import Incident, Resource, RoadCondition
from app.routing.graph import get_graph
from app.schemas.api import IncidentCreate, IncidentUpdate, ResourceUpdate
from app.services.scenario_service import get_scenario, log_event
from app.simulation.generator import location_label
from app.simulation.profiles import default_priority, default_requirements, service_minutes


def list_incidents(db: Session, scenario_id: int, status: str | None = None,
                   priority: str | None = None, category: str | None = None,
                   q: str | None = None) -> list[Incident]:
    stmt = select(Incident).where(Incident.scenario_id == scenario_id)
    if status:
        stmt = stmt.where(Incident.status == status)
    if priority:
        stmt = stmt.where(Incident.priority == priority)
    if category:
        stmt = stmt.where(Incident.category == category)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Incident.code.ilike(like), Incident.location_label.ilike(like),
                              Incident.notes.ilike(like)))
    return list(db.scalars(stmt.order_by(Incident.reported_minute, Incident.code)))


def get_incident(db: Session, incident_id: int) -> Incident:
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(404, f"Incident {incident_id} not found")
    return inc


def create_incident(db: Session, scenario_id: int, body: IncidentCreate) -> Incident:
    sc = get_scenario(db, scenario_id)
    g = get_graph()
    node = g.nearest_node(body.lat, body.lon)
    codes = [int(i.code.split("-")[1]) for i in sc.incidents if i.code.startswith("INC-")]
    code = f"INC-{(max(codes) + 1 if codes else 1):04d}"
    reqs = ([r.model_dump() for r in body.requirements] if body.requirements
            else default_requirements(body.category, body.severity))
    inc = Incident(scenario_id=sc.id, code=code, category=body.category, severity=body.severity,
                   priority=body.priority or default_priority(body.category, body.severity),
                   lat=body.lat, lon=body.lon, node_id=node,
                   location_label=location_label(g, node), reported_minute=body.reported_minute,
                   status="open", requirements=reqs,
                   service_minutes=service_minutes(body.category), notes=body.notes)
    db.add(inc)
    log_event(db, sc.id, "incident", f"{code} created: {body.category} ({inc.priority})")
    db.commit()
    db.refresh(inc)
    return inc


def update_incident(db: Session, incident_id: int, body: IncidentUpdate) -> Incident:
    inc = get_incident(db, incident_id)
    data = body.model_dump(exclude_unset=True)
    if "requirements" in data and data["requirements"] is not None:
        data["requirements"] = [r.model_dump() if hasattr(r, "model_dump") else r
                                for r in body.requirements or []]
    for k, v in data.items():
        if v is not None:
            setattr(inc, k, v)
    log_event(db, inc.scenario_id, "incident", f"{inc.code} updated ({', '.join(data)})")
    db.commit()
    db.refresh(inc)
    return inc


def close_incident(db: Session, incident_id: int) -> Incident:
    inc = get_incident(db, incident_id)
    inc.status = "closed"
    log_event(db, inc.scenario_id, "incident", f"{inc.code} closed")
    db.commit()
    db.refresh(inc)
    return inc


def delete_incident(db: Session, incident_id: int) -> None:
    inc = get_incident(db, incident_id)
    log_event(db, inc.scenario_id, "incident", f"{inc.code} deleted")
    db.delete(inc)
    db.commit()


def list_resources(db: Session, scenario_id: int, rtype: str | None = None,
                   state: str | None = None, base_id: str | None = None) -> list[Resource]:
    stmt = select(Resource).where(Resource.scenario_id == scenario_id)
    if rtype:
        stmt = stmt.where(Resource.rtype == rtype)
    if state:
        stmt = stmt.where(Resource.state == state)
    if base_id:
        stmt = stmt.where(Resource.base_id == base_id)
    return list(db.scalars(stmt.order_by(Resource.code)))


def update_resource(db: Session, resource_id: int, body: ResourceUpdate) -> Resource:
    r = db.get(Resource, resource_id)
    if r is None:
        raise HTTPException(404, f"Resource {resource_id} not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is not None:
            setattr(r, k, v)
    log_event(db, r.scenario_id, "resource", f"{r.code} updated ({', '.join(data)})")
    db.commit()
    db.refresh(r)
    return r


def toggle_condition(db: Session, condition_id: int, active: bool) -> RoadCondition:
    c = db.get(RoadCondition, condition_id)
    if c is None:
        raise HTTPException(404, "Road condition not found")
    c.active = active
    log_event(db, c.scenario_id, "road", f"{c.label} {'activated' if active else 'cleared'}")
    db.commit()
    return c
