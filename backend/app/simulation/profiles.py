"""Load the editable incident profiles and simulation parameters from data/seed_data."""

from __future__ import annotations

import json
from functools import lru_cache

from app.config import settings
from app.csp.model import SlotRequirement

CATEGORIES = ("medical", "fire", "road_accident", "flood", "manhole", "earthquake")


@lru_cache
def profiles() -> dict:
    with open(settings.data_dir / "seed_data" / "incident_profiles.json", encoding="utf-8") as fh:
        data = json.load(fh)
    return {k: v for k, v in data.items() if not k.startswith("_")}


@lru_cache
def sim_config() -> dict:
    with open(settings.data_dir / "seed_data" / "simulation_config.json", encoding="utf-8") as fh:
        return json.load(fh)


def default_requirements(category: str, severity: int) -> list[dict]:
    return [dict(r) for r in profiles()[category]["requirements_by_severity"][str(severity)]]


def default_priority(category: str, severity: int) -> str:
    return profiles()[category]["priority_by_severity"][str(severity)]


def service_minutes(category: str) -> float:
    return float(profiles()[category]["service_minutes"])


def expand_requirements(reqs: list[dict]) -> list[SlotRequirement]:
    """Requirement entries (with ``count``) → one SlotRequirement per slot variable."""
    out: list[SlotRequirement] = []
    for r in reqs:
        for _ in range(int(r.get("count", 1))):
            out.append(SlotRequirement(
                rtype=r["type"], capabilities=frozenset(r.get("capabilities", [])),
                min_capacity=int(r.get("min_capacity", 1)), persons=int(r.get("persons", 0)),
                allow_joint=bool(r.get("allow_joint", True)),
            ))
    return out
