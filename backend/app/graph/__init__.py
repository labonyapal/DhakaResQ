"""Assignment 3 – graph layer for adversarial emergency routing.

Reuses the Assignment 2 OSM ``RoadGraph`` strictly read-only and adds:

* ``game_graph``  – the full Dhaka graph and benchmark subsets extracted from it,
* ``road_state``  – per-edge road attributes (congestion, waterlogging, damage, safety, blockage),
* ``objective``   – the coordinator's configurable route-cost / utility function,
* ``paths``       – A* searches used by the game model.
"""
