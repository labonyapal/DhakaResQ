"""Committed vs. proposed allocation state.

* **Committed state** is what the incident and resource tables hold. Only ``commit_run`` writes
  it; the unit-to-incident detail comes from the assignment rows of committed runs.
* A **proposal** is the newest uncommitted run created after the last commit. Solving never
  touches incident or resource state, so a proposal changes nothing until it is committed.
  Runs older than the last commit are superseded: the pending incident set changed under them,
  and ``commit_run`` would refuse them anyway.

Every count here comes from stored assignment rows and table state. Nothing is hardcoded.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Assignment, ExperimentRun, Scenario

# Incidents with these statuses enter the next CSP (nothing committed to them yet).
ALLOCATABLE_STATUSES = ("open", "unallocated")


def incident_outcomes(rows: Iterable[Assignment]) -> dict[str, str]:
    """incident code → allocated | partial | unallocated, from its slot rows."""
    flags: dict[str, list[bool]] = defaultdict(list)
    for a in rows:
        flags[a.incident_code].append(a.status == "assigned")
    return {code: "allocated" if all(f) else ("partial" if any(f) else "unallocated")
            for code, f in flags.items()}


def allocation_counts(rows: Iterable[Assignment]) -> dict:
    """Incident and slot totals for a set of assignment rows (one rule for proposal and committed)."""
    rows = list(rows)
    outcomes = incident_outcomes(rows)
    filled = [a for a in rows if a.status == "assigned"]
    return {
        "incidents": len(outcomes),
        "fully_allocated": sum(1 for s in outcomes.values() if s == "allocated"),
        "partially_allocated": sum(1 for s in outcomes.values() if s == "partial"),
        "unallocated": sum(1 for s in outcomes.values() if s == "unallocated"),
        "slots_filled": len(filled),
        "slots_total": len(rows),
        "units_used": len({c for a in filled for c in a.resource_codes}),
    }


def committed_runs(db: Session, scenario_id: int) -> list[ExperimentRun]:
    return list(db.scalars(select(ExperimentRun)
                           .where(ExperimentRun.scenario_id == scenario_id,
                                  ExperimentRun.committed.is_(True))
                           .order_by(ExperimentRun.id)))


def committed_assignments(runs: list[ExperimentRun]) -> dict[str, list[Assignment]]:
    """incident code → slot rows of the most recent committed run that covered it."""
    out: dict[str, list[Assignment]] = {}
    for run in runs:  # ascending id, so a later commit wins
        per_inc: dict[str, list[Assignment]] = defaultdict(list)
        for a in run.assignments:
            per_inc[a.incident_code].append(a)
        out.update(per_inc)
    return out


def unit_commitments(db: Session, scenario_id: int) -> dict[str, list[str]]:
    """unit code → incident codes it is committed to (a unit can serve non-overlapping slots)."""
    out: dict[str, list[str]] = defaultdict(list)
    for code, rows in committed_assignments(committed_runs(db, scenario_id)).items():
        for a in rows:
            if a.status == "assigned":
                for u in a.resource_codes:
                    if code not in out[u]:
                        out[u].append(code)
    return dict(out)


def latest_proposal(db: Session, scenario_id: int,
                    last_committed_id: int | None) -> ExperimentRun | None:
    stmt = select(ExperimentRun).where(ExperimentRun.scenario_id == scenario_id,
                                       ExperimentRun.committed.is_(False))
    if last_committed_id is not None:
        stmt = stmt.where(ExperimentRun.id > last_committed_id)
    return db.scalars(stmt.order_by(ExperimentRun.id.desc()).limit(1)).first()


def proposal_issues(sc: Scenario, run: ExperimentRun) -> list[str]:
    """Cheap reasons this proposal cannot be committed as-is. ``commit_run`` still runs the full
    re-validation; this check is only for display."""
    if not run.metrics.get("solution_found"):
        return ["The solver produced no assignment"]
    issues = [] if run.feasible else ["Failed validation (hard-constraint violations)"]
    pending = {i.code for i in sc.incidents if i.status in ALLOCATABLE_STATUSES}
    covered = {a.incident_code for a in run.assignments}
    if n := len(pending - covered):
        issues.append(f"{n} pending incident(s) are not in this proposal (added or reopened after it)")
    if n := len(covered - pending):
        issues.append(f"{n} incident(s) in this proposal are no longer pending")
    state = {r.code: r.state for r in sc.resources}
    used = {c for a in run.assignments if a.status == "assigned" for c in a.resource_codes}
    if n := sum(1 for c in used if state.get(c) != "available"):
        issues.append(f"{n} proposed unit(s) are no longer available")
    return issues
