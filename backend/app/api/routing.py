from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routing.graph import get_graph
from app.schemas.api import RouteRequest
from app.services import routing_service as svc

router = APIRouter(tags=["network & routing"])


@router.get("/network/meta")
def network_meta():
    return svc.network_meta()


@router.get("/network/roads")
def roads(level: str = "major"):
    if level not in ("major", "tertiary"):
        raise HTTPException(422, "level must be 'major' or 'tertiary'")
    return svc.roads_geojson(level)


@router.get("/scenarios/{scenario_id}/road-conditions")
def road_conditions(scenario_id: int, db: Session = Depends(get_db)):
    return svc.conditions_geojson(db, scenario_id)


@router.post("/scenarios/{scenario_id}/route")
def route(scenario_id: int, body: RouteRequest, db: Session = Depends(get_db)):
    if body.unit_code and body.incident_code:
        return svc.route_for_unit(db, scenario_id, body.unit_code, body.incident_code)
    if None in (body.from_lat, body.from_lon, body.to_lat, body.to_lon):
        raise HTTPException(422, "Give unit_code+incident_code or from/to coordinates")
    g = get_graph()
    return svc.route(db, scenario_id, g.nearest_node(body.from_lat, body.from_lon),
                     g.nearest_node(body.to_lat, body.to_lon))


@router.get("/scenarios/{scenario_id}/incidents/{incident_id}/candidates")
def candidates(scenario_id: int, incident_id: int, db: Session = Depends(get_db)):
    return svc.candidates(db, scenario_id, incident_id)
