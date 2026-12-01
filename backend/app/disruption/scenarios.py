"""Assignment 3 simulation scenarios A–I.

A scenario = a baseline road-condition profile + the set of actions the Disruption Agent may
use. Every scenario can also be run as its own *no-disruption baseline* (same profile, same
seed, MIN restricted to "no disruption") for before/after comparisons.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.disruption.actions import (
    BLOCK, CONGESTION_UP, FALSE_CONGESTION, FALSE_SAFETY, FALSE_WATER, NOOP, WATER_DOWN, WATER_UP,
)


@dataclass(frozen=True)
class Scenario:
    key: str
    letter: str
    title: str
    profile: str
    allowed: tuple[str, ...]
    description: str
    max_blocks: int = 2

    def as_dict(self) -> dict:
        return {"key": self.key, "letter": self.letter, "title": self.title,
                "profile": self.profile, "allowed_actions": list(self.allowed),
                "description": self.description, "max_blocks": self.max_blocks}

    def baseline(self) -> "Scenario":
        return Scenario(self.key, self.letter, f"{self.title} – no-disruption baseline",
                        self.profile, (NOOP,), "Same conditions and seed; MIN never acts.")


SCENARIOS: dict[str, Scenario] = {s.key: s for s in [
    Scenario("normal", "A", "Normal traffic", "normal", (CONGESTION_UP, BLOCK, NOOP),
             "Ordinary congestion; MIN may add congestion or close a road."),
    Scenario("heavy_traffic", "B", "Heavy traffic", "heavy_traffic", (CONGESTION_UP, BLOCK, NOOP),
             "Citywide heavy congestion with jam hotspots; MIN may worsen congestion or close a road."),
    Scenario("waterlogging", "C", "Heavy rainfall / waterlogging", "heavy_rain",
             (WATER_UP, WATER_DOWN, NOOP),
             "Rain-driven waterlogging zones; MIN may raise or lower waterlogging."),
    Scenario("blockage", "D", "Road blockage", "normal", (BLOCK, NOOP),
             "MIN may close up to three road segments ahead of the vehicle.", max_blocks=3),
    Scenario("false_congestion", "E", "False congestion information", "heavy_traffic",
             (FALSE_CONGESTION, NOOP),
             "MIN under-reports congestion (e.g. actual 80 → reported 20) to lure the coordinator."),
    Scenario("false_waterlogging", "F", "False waterlogging information", "heavy_rain",
             (FALSE_WATER, NOOP),
             "MIN under-reports waterlogging (e.g. actual 70 → reported 30)."),
    Scenario("false_safety", "G", "False road-safety information", "unsafe", (FALSE_SAFETY, NOOP),
             "MIN reports unsafe roads (actual safety ≤ 50) as safe (90)."),
    Scenario("combined", "H", "Combined disruptions", "combined",
             (BLOCK, WATER_UP, CONGESTION_UP, FALSE_SAFETY, FALSE_CONGESTION, FALSE_WATER,
              WATER_DOWN, NOOP),
             "Heavy traffic + rainfall + unsafe pockets; MIN may use every action type."),
    Scenario("no_disruption", "I", "No-disruption baseline", "normal", (NOOP,),
             "Normal conditions; the Disruption Agent never acts."),
]}
