"""Preprocess the raw OpenStreetMap Overpass extract into a compact routing graph.

Run once (output is committed to data/osm):

    python -m app.routing.graph_builder

Input : data/osm/dhaka_raw.json        (Overpass JSON: highway ways + all their nodes)
Output: data/osm/dhaka_graph.json.gz   (contracted graph with full segment geometry)

Preprocessing steps
-------------------
1. Keep every OSM node referenced by a drivable highway way (no nodes are dropped, so the
   geometry of the full network is preserved).
2. Mark *graph vertices*: way endpoints and any node shared by two or more ways (or repeated in
   one way). Pure shape points (degree-2 nodes inside a single way) become edge geometry.
3. Split every way at graph vertices → one edge per road segment, with haversine length,
   highway class, direction (oneway / oneway=-1 / roundabout) and the intermediate geometry.
"""

from __future__ import annotations

import gzip
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings

HIGHWAY_CLASSES = [
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link", "unclassified",
    "residential", "living_street", "service",
]


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _direction(tags: dict) -> int:
    """0 = two-way, 1 = forward only, -1 = backward only."""
    ow = tags.get("oneway", "").lower()
    if ow in ("yes", "true", "1"):
        return 1
    if ow == "-1":
        return -1
    if ow == "no":
        return 0
    if tags.get("junction") in ("roundabout", "circular") or tags.get("highway") == "motorway":
        return 1
    return 0


def build(raw_path: Path, out_path: Path) -> dict:
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)

    coords: dict[int, tuple[float, float]] = {}
    ways: list[dict] = []
    for el in raw["elements"]:
        if el["type"] == "node":
            coords[el["id"]] = (el["lat"], el["lon"])
        elif el["type"] == "way" and el.get("tags", {}).get("highway") in HIGHWAY_CLASSES:
            ways.append(el)

    usage: Counter[int] = Counter()
    for w in ways:
        nds = [n for n in w["nodes"] if n in coords]
        w["nodes"] = nds
        for n in nds:
            usage[n] += 1
        if nds:
            usage[nds[0]] += 1  # endpoints are always vertices
            usage[nds[-1]] += 1

    vertex_ids = sorted(n for n, c in usage.items() if c >= 2)
    vidx = {n: i for i, n in enumerate(vertex_ids)}

    eu, ev, elen, ecls, eone, egeom, eway, ename = [], [], [], [], [], [], [], []
    for w in ways:
        nds = w["nodes"]
        if len(nds) < 2:
            continue
        tags = w.get("tags", {})
        cls = HIGHWAY_CLASSES.index(tags["highway"])
        direction = _direction(tags)
        name = tags.get("name:en") or tags.get("name") or ""
        start = 0
        for k in range(1, len(nds)):
            if nds[k] in vidx:
                seg = nds[start : k + 1]
                if direction == -1:
                    seg = seg[::-1]
                length = sum(
                    haversine_m(*coords[seg[t]], *coords[seg[t + 1]]) for t in range(len(seg) - 1)
                )
                if seg[0] != seg[-1] and length > 0:
                    eu.append(vidx[seg[0]])
                    ev.append(vidx[seg[-1]])
                    elen.append(round(length, 1))
                    ecls.append(cls)
                    eone.append(1 if direction != 0 else 0)
                    inner = []
                    for n in seg[1:-1]:
                        la, lo = coords[n]
                        inner.extend((round(la * 1e6), round(lo * 1e6)))
                    egeom.append(inner)
                    eway.append(w["id"])
                    ename.append(name)
                start = k

    meta = {
        "source": "OpenStreetMap contributors via Overpass API (ODbL)",
        "overpass_timestamp_osm_base": raw.get("osm3s", {}).get("timestamp_osm_base"),
        "bbox": {"south": 23.69, "west": 90.33, "north": 23.90, "east": 90.50},
        "highway_filter": HIGHWAY_CLASSES,
        "raw_osm_nodes": len(coords),
        "raw_osm_ways": len(ways),
        "graph_vertices": len(vertex_ids),
        "graph_edges": len(eu),
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    out = {
        "meta": meta,
        "classes": HIGHWAY_CLASSES,
        "node_osm_id": vertex_ids,
        "node_lat": [round(coords[n][0] * 1e6) for n in vertex_ids],
        "node_lon": [round(coords[n][1] * 1e6) for n in vertex_ids],
        "edge_u": eu, "edge_v": ev, "edge_len": elen, "edge_cls": ecls, "edge_oneway": eone,
        "edge_geom": egeom, "edge_way": eway, "edge_name": ename,
    }
    with gzip.open(out_path, "wt", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    return meta


def main() -> None:
    osm_dir = settings.data_dir / "osm"
    meta = build(osm_dir / "dhaka_raw.json", osm_dir / "dhaka_graph.json.gz")
    json.dump(meta, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
