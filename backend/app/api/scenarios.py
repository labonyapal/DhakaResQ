from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import ResourceBase, Scenario
from app.schemas.api import BaseOut, GenerateRequest, LoadRequest
from app.services import scenario_service as svc
from app.simulation.generator import GenParams

router = APIRouter(tags=["scenarios"])


@router.get("/bases", response_model=list[BaseOut])
def list_bases(db: Session = Depends(get_db)):
    return list(db.scalars(select(ResourceBase).order_by(ResourceBase.id)))


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db)):
    return [svc.scenario_brief(s) for s in db.scalars(select(Scenario).order_by(Scenario.id.desc()))]


@router.post("/scenarios/generate", status_code=201)
def generate(body: GenerateRequest, db: Session = Depends(get_db)):
    sc = svc.generate_scenario(db, GenParams(**body.model_dump()))
    return svc.scenario_brief(sc)


@router.get("/scenarios/files")
def scenario_files():
    return {"files": svc.list_scenario_files()}


@router.post("/scenarios/load", status_code=201)
def load(body: LoadRequest, db: Session = Depends(get_db)):
    return svc.scenario_brief(svc.load_scenario_file(db, body.filename))


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: int, db: Session = Depends(get_db)):
    return svc.scenario_brief(svc.get_scenario(db, scenario_id))


@router.get("/scenarios/{scenario_id}/summary")
def summary(scenario_id: int, db: Session = Depends(get_db)):
    return svc.summary(db, scenario_id)


@router.post("/scenarios/{scenario_id}/reset")
def reset(scenario_id: int, db: Session = Depends(get_db)):
    return svc.scenario_brief(svc.reset_scenario(db, scenario_id))


@router.post("/scenarios/{scenario_id}/export")
def export(scenario_id: int, db: Session = Depends(get_db)):
    return {"filename": svc.export_scenario(db, scenario_id)}


@router.delete("/scenarios/{scenario_id}", status_code=204)
def delete(scenario_id: int, db: Session = Depends(get_db)):
    svc.delete_scenario(db, scenario_id)
