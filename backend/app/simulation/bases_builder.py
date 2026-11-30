"""Build data/seed_data/bases.json from the OSM facility extract.

    python -m app.simulation.bases_builder

* Hospitals and fire stations: real OSM locations/names (amenity=hospital / fire_station),
  filtered to general hospitals and de-duplicated spatially. Unit counts attached later by the
  scenario generator are SIMULATED – OSM does not carry fleet sizes.
* Rescue-team bases: no open dataset exists, so a fixed set of SIMULATED bases is defined in
  ``RESCUE_BASES`` (area centroids) and clearly labelled as such.
"""

from __future__ import annotations

import json
import math
import re

from app.config import settings

EXCLUDE = re.compile(
    r"eye|dental|homeo|homio|diagnos|pharmac|clinic|nursing|center|centre|health care|"
    r"dispensary|stopes|lab\b|cabin|block|instrument|mosque|training|community|unknown|"
    r"sans frontieres|chamber|consult|physio|ent\b|skin|psychi|maternity|kidney",
    re.I,
)

RESCUE_BASES = [
    ("RSC-01", "Rescue Base – Mirpur (simulated)", 23.8069, 90.3687),
    ("RSC-02", "Rescue Base – Uttara (simulated)", 23.8740, 90.3990),
    ("RSC-03", "Rescue Base – Gulshan/Badda (simulated)", 23.7805, 90.4250),
    ("RSC-04", "Rescue Base – Motijheel (simulated)", 23.7310, 90.4180),
    ("RSC-05", "Rescue Base – Dhanmondi (simulated)", 23.7470, 90.3740),
    ("RSC-06", "Rescue Base – Jatrabari (simulated)", 23.7100, 90.4350),
    ("RSC-07", "Rescue Base – Mohammadpur (simulated)", 23.7600, 90.3590),
    ("RSC-08", "Rescue Base – Tejgaon (simulated)", 23.7640, 90.3990),
]


def _dist_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    dy = (a[0] - b[0]) * 111_320
    dx = (a[1] - b[1]) * 111_320 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def _pick(elements: list[dict], amenity: str, min_sep_m: float, limit: int) -> list[dict]:
    rows = []
    for e in elements:
        tags = e.get("tags", {})
        if tags.get("amenity") != amenity:
            continue
        name = tags.get("name:en") or tags.get("name") or ""
        if not name or EXCLUDE.search(name):
            continue
        lat = e.get("lat", e.get("center", {}).get("lat"))
        lon = e.get("lon", e.get("center", {}).get("lon"))
        if lat is None:
            continue
        score = 0
        if amenity == "hospital":
            score += 3 if re.search(r"medical college|general hospital|institute", name, re.I) else 0
            score += 2 if tags.get("emergency") == "yes" else 0
            score += 1 if re.search(r"hospital", name, re.I) else 0
        rows.append({"name": name, "lat": lat, "lon": lon, "osm_id": f"{e['type']}/{e['id']}",
                     "score": score})
    rows.sort(key=lambda r: (-r["score"], r["name"]))
    chosen: list[dict] = []
    for r in rows:
        if all(_dist_m((r["lat"], r["lon"]), (c["lat"], c["lon"])) >= min_sep_m for c in chosen):
            chosen.append(r)
        if len(chosen) >= limit:
            break
    return chosen


def main() -> None:
    src = settings.data_dir / "osm" / "dhaka_facilities_raw.json"
    with open(src, encoding="utf-8") as fh:
        raw = json.load(fh)
    bbox = (23.70, 90.34, 23.89, 90.49)
    els = [e for e in raw["elements"]
           if bbox[0] <= e.get("lat", e.get("center", {}).get("lat", 0)) <= bbox[2]
           and bbox[1] <= e.get("lon", e.get("center", {}).get("lon", 0)) <= bbox[3]]
    hospitals = _pick(els, "hospital", min_sep_m=1200, limit=24)
    fires = _pick(els, "fire_station", min_sep_m=700, limit=20)
    bases = []
    for i, h in enumerate(hospitals, 1):
        bases.append({"id": f"HSP-{i:02d}", "kind": "hospital", "name": h["name"], "lat": h["lat"],
                      "lon": h["lon"], "source": "OSM", "osm_ref": h["osm_id"]})
    for i, f in enumerate(fires, 1):
        bases.append({"id": f"FST-{i:02d}", "kind": "fire_station", "name": f["name"],
                      "lat": f["lat"], "lon": f["lon"], "source": "OSM", "osm_ref": f["osm_id"]})
    for bid, name, lat, lon in RESCUE_BASES:
        bases.append({"id": bid, "kind": "rescue_base", "name": name, "lat": lat, "lon": lon,
                      "source": "SIMULATED", "osm_ref": None})
    out = settings.data_dir / "seed_data" / "bases.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"note": "Hospital/fire-station locations from OpenStreetMap (ODbL); rescue "
                           "bases are simulated. No unit counts are stored here.",
                   "bases": bases}, fh, indent=2, ensure_ascii=False)
    print(f"{len(hospitals)} hospitals, {len(fires)} fire stations, {len(RESCUE_BASES)} rescue bases")
    for b in bases:
        print(f"  {b['id']}  {b['name']}")


if __name__ == "__main__":
    main()
