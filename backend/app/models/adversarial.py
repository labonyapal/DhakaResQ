"""Assignment 3 persistence: live adversarial runs, in their OWN table and metadata.

The table is created lazily the first time Assignment 3 stores a run, so Assignment 2's
schema, startup and data are untouched while Assignment 3 is not used. Assignment 2's
``experiment_runs`` and Assignment 3's ``a3_runs`` are never mixed.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class A3Base(DeclarativeBase):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AdversarialRun(A3Base):
    __tablename__ = "a3_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    kind: Mapped[str] = mapped_column(String(20), index=True)  # episode | decision
    source: Mapped[str] = mapped_column(String(20), default="live")  # always LIVE here
    graph: Mapped[str] = mapped_column(String(40))
    scenario: Mapped[str] = mapped_column(String(40))
    algorithm: Mapped[str] = mapped_column(String(40))
    seed: Mapped[int] = mapped_column(Integer)
    runtime_ms: Mapped[float] = mapped_column(Float, default=0.0)
    config: Mapped[dict] = mapped_column(JSON)
    summary: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
