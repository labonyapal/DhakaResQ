"""Assignment 3 REST endpoints - all under ``/api/a3`` and logically separate from Assignment 2."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.adversarial import DecisionRequest, EpisodeRequest, SnapRequest
from app.services import adversarial_service as svc

router = APIRouter(prefix="/a3", tags=["assignment 3 - adversarial routing"])


@router.get("/status")
def status():
    """Assignment 3 is an optional mode; reports which of its resources have been loaded."""
    return svc.status()


@router.get("/meta")
def meta():
    """Graphs (full + benchmark subsets), scenarios A-I, algorithms, actions, default weights."""
    return svc.meta()


@router.post("/snap")
def snap(body: SnapRequest):
    """Snap a map click to the nearest intersection of the chosen game graph."""
    return svc.snap(body.graph, body.lat, body.lon)


@router.get("/graphs/{name}/roads")
def roads(name: str, scenario: str = "combined", seed: int = 1,
          src_lat: float | None = None, src_lon: float | None = None,
          dst_lat: float | None = None, dst_lon: float | None = None,
          limit: int = Query(9000, ge=100, le=20000)):
    """Road segments with their simulated initial attributes for the map layer."""
    src = (src_lat, src_lon) if src_lat is not None and src_lon is not None else None
    dst = (dst_lat, dst_lon) if dst_lat is not None and dst_lon is not None else None
    return svc.roads(name, scenario, seed, src, dst, limit)


@router.post("/episodes")
def episode(body: EpisodeRequest, db: Session = Depends(get_db)):
    """Play a full game (MAX and MIN alternate until the destination is reached or the game
    ends) plus the no-disruption baseline. Stored as a LIVE run."""
    return svc.episode(db, body)


@router.post("/decisions")
def decision(body: DecisionRequest, db: Session = Depends(get_db)):
    """Compare Minimax, Alpha-Beta and MCTS (several rollout budgets x seeds) on the same
    initial decision. Stored as a LIVE run."""
    return svc.decision(db, body)


@router.get("/runs")
def runs(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    return svc.list_runs(db, limit)


@router.get("/runs/{run_id}")
def run(run_id: int, db: Session = Depends(get_db)):
    return svc.get_run(db, run_id)


@router.get("/benchmarks")
def benchmarks():
    """PRECOMPUTED network-size / rollout-budget / scenario benchmark results (measured)."""
    return svc.benchmarks()
