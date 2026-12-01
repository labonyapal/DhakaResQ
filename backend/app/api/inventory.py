from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.api import (
    IncidentCreate, IncidentOut, IncidentUpdate, ResourceOut, ResourceUpdate, RoadConditionToggle,
)
from app.services import inventory_service as svc
from app.services.allocation_state import unit_commitments

router = APIRouter(tags=["incidents & resources"])


@router.get("/scenarios/{scenario_id}/incidents", response_model=list[IncidentOut])
def list_incidents(scenario_id: int, status: str | None = None, priority: str | None = None,
                   category: str | None = None, q: str | None = None,
                   db: Session = Depends(get_db)):
    return svc.list_incidents(db, scenario_id, status, priority, category, q)


@router.post("/scenarios/{scenario_id}/incidents", response_model=IncidentOut, status_code=201)
def create_incident(scenario_id: int, body: IncidentCreate, db: Session = Depends(get_db)):
    return svc.create_incident(db, scenario_id, body)


@router.get("/incidents/{incident_id}", response_model=IncidentOut)
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    return svc.get_incident(db, incident_id)


@router.patch("/incidents/{incident_id}", response_model=IncidentOut)
def update_incident(incident_id: int, body: IncidentUpdate, db: Session = Depends(get_db)):
    return svc.update_incident(db, incident_id, body)


@router.post("/incidents/{incident_id}/close", response_model=IncidentOut)
def close_incident(incident_id: int, db: Session = Depends(get_db)):
    return svc.close_incident(db, incident_id)


@router.delete("/incidents/{incident_id}", status_code=204)
def delete_incident(incident_id: int, db: Session = Depends(get_db)):
    svc.delete_incident(db, incident_id)


@router.get("/scenarios/{scenario_id}/resources", response_model=list[ResourceOut])
def list_resources(scenario_id: int, rtype: str | None = None, state: str | None = None,
                   base_id: str | None = None, db: Session = Depends(get_db)):
    held = unit_commitments(db, scenario_id)
    return [ResourceOut.model_validate(r).model_copy(
                update={"assigned_incidents": held.get(r.code, []) if r.state != "available" else []})
            for r in svc.list_resources(db, scenario_id, rtype, state, base_id)]


@router.patch("/resources/{resource_id}", response_model=ResourceOut)
def update_resource(resource_id: int, body: ResourceUpdate, db: Session = Depends(get_db)):
    return svc.update_resource(db, resource_id, body)


@router.patch("/road-conditions/{condition_id}")
def toggle_condition(condition_id: int, body: RoadConditionToggle, db: Session = Depends(get_db)):
    c = svc.toggle_condition(db, condition_id, body.active)
    return {"id": c.id, "active": c.active}
