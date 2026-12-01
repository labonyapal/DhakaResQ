from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import ExperimentRun
from app.schemas.api import CompareRequest, SolveRequest
from app.services import allocation_service as svc
from app.services.allocation_state import committed_assignments, committed_runs
from app.services.scenario_service import get_scenario, run_brief

router = APIRouter(tags=["CSP allocation & experiments"])


@router.post("/scenarios/{scenario_id}/ac3")
def run_ac3(scenario_id: int, db: Session = Depends(get_db)):
    """Build the CSP for pending incidents and run AC-3 only (domain statistics + wipeouts)."""
    return svc.run_ac3(db, scenario_id)


@router.post("/scenarios/{scenario_id}/solve", status_code=201)
def solve(scenario_id: int, body: SolveRequest, db: Session = Depends(get_db)):
    """AC-3 → chosen algorithm → independent validation → persisted run."""
    lim = svc.default_limits(seed=body.seed, time_limit_s=body.time_limit_s,
                             node_limit=body.node_limit, max_iterations=body.max_iterations,
                             max_restarts=body.max_restarts)
    run = svc.solve(db, scenario_id, body.algorithm, lim)
    return run_detail(run)


@router.post("/scenarios/{scenario_id}/compare", status_code=201)
def compare(scenario_id: int, body: CompareRequest, db: Session = Depends(get_db)):
    """Run the selected algorithms on identical inputs for each seed and aggregate metrics."""
    lim = svc.default_limits(time_limit_s=body.time_limit_s, node_limit=body.node_limit,
                             max_iterations=body.max_iterations, max_restarts=body.max_restarts)
    return svc.compare(db, scenario_id, body.seeds, lim, body.algorithms)


@router.get("/scenarios/{scenario_id}/committed-assignments")
def committed(scenario_id: int, db: Session = Depends(get_db)):
    """Committed slot rows per incident (what was dispatched), independent of newer proposals."""
    get_scenario(db, scenario_id)
    rows = committed_assignments(committed_runs(db, scenario_id))
    return {code: [assignment_row(a) for a in rs] for code, rs in rows.items()}


@router.get("/runs")
def list_runs(scenario_id: int | None = None, batch_id: str | None = None, limit: int = 100,
              db: Session = Depends(get_db)):
    stmt = select(ExperimentRun).order_by(ExperimentRun.id.desc()).limit(min(limit, 500))
    if scenario_id is not None:
        stmt = stmt.where(ExperimentRun.scenario_id == scenario_id)
    if batch_id:
        stmt = stmt.where(ExperimentRun.batch_id == batch_id)
    return [run_brief(r) for r in db.scalars(stmt)]


@router.get("/runs/batches/{batch_id}/aggregate")
def batch_aggregate(batch_id: str, db: Session = Depends(get_db)):
    runs = [run_brief(r) for r in db.scalars(
        select(ExperimentRun).where(ExperimentRun.batch_id == batch_id))]
    return {"batch_id": batch_id, "runs": runs, "aggregate": svc.aggregate(runs)}


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)):
    return run_detail(svc.get_run(db, run_id))


@router.post("/runs/{run_id}/commit")
def commit(run_id: int, db: Session = Depends(get_db)):
    return svc.commit_run(db, run_id)


def run_detail(run: ExperimentRun) -> dict:
    out = run_brief(run)
    out["scenario_id"] = run.scenario_id
    out["environment"] = run.environment
    out["assignments"] = [assignment_row(a) for a in run.assignments]
    return out


def assignment_row(a) -> dict:
    return {"slot_id": a.slot_id, "incident": a.incident_code, "resource_type": a.resource_type,
            "priority": a.priority, "rank": a.rank, "units": a.resource_codes, "status": a.status,
            "travel_minutes": a.travel_minutes, "distance_km": a.distance_km, "cost": a.cost,
            "domain_size_initial": a.domain_size_initial,
            "domain_size_after_ac3": a.domain_size_after_ac3, "reason": a.reason, "run_id": a.run_id}
