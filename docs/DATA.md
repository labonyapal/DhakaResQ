# Data sources, preprocessing and assumptions

## 1. OpenStreetMap road network

| Item | Value |
|---|---|
| Source | OpenStreetMap contributors, via the Overpass API (mirror `maps.mail.ru/osm/tools/overpass`) |
| Licence | ODbL 1.0, with attribution shown on the map and in the API description |
| Extraction | 2026-11-30, OSM base timestamp `2026-11-30T14:47:51Z` |
| Bounding box | S 23.69, W 90.33, N 23.90, E 90.50 (Dhaka city and its immediate surroundings) |
| Highway filter | motorway, trunk, primary, secondary, tertiary (and their `_link`s), unclassified, residential, living_street, service |
| Raw size | **159,843 OSM nodes**, 30,157 ways (`data/osm/dhaka_raw.json`, 21 MB) |
| Routing graph | **49,721 vertices**, 64,951 edges; largest strongly connected component has 48,620 vertices |

Overpass query used for the road network:

```
[out:json][timeout:240];
(way["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link|living_street|service)$"](23.69,90.33,23.90,90.50););
(._;>;);
out body;
```

**Preprocessing** (`backend/app/routing/graph_builder.py`):

* No node is dropped.
* Way endpoints, and nodes shared by more than one way, become graph vertices. Intermediate shape points are kept as edge geometry, so routes are drawn along the real road shape.
* Edge length is the haversine sum over the full geometry.
* Direction follows `oneway=yes|-1`, `junction=roundabout` and motorways.
* Incident and base locations are snapped (grid spatial index, ~550 m cells) to the nearest vertex in the largest SCC, so every snapped point is mutually reachable when no roads are closed.

**Limitations:**

* Turn restrictions, lanes and `maxspeed` are ignored.
* Some OSM `oneway` tags may be wrong or missing.
* The bbox clips some peripheral roads, so routes near the boundary may be longer than in reality.

## 2. Facilities

Downloaded from OpenStreetMap with `nwr["amenity"="hospital"]` and `nwr["amenity"="fire_station"]` over the same bbox.

* **Hospitals:** 457 in OSM. 24 general hospitals and medical colleges were selected (≥ 1.2 km apart; clinics, diagnostic centres, eye/dental clinics and similar excluded).
* **Fire stations:** 29 in OSM. 16 were kept after de-duplication (≥ 700 m apart) and after excluding non-stations (for example a mosque and an equipment shop).
* **Rescue-team bases:** no open dataset exists. Eight **simulated** bases are placed at area centroids (Mirpur, Uttara, Gulshan/Badda, Motijheel, Dhanmondi, Jatrabari, Mohammadpur, Tejgaon) and labelled "(simulated)".

OSM supplies names and locations only. **No fleet sizes, capacities or staffing are taken from, or claimed to come from, any official source.**

## 3. Simulation assumptions (all editable in `data/seed_data/`)

| Assumption | Value | Where |
|---|---|---|
| Response windows | super-emergency 30, emergency 60, less-urgent 120 min (assignment parameters, **not** official standards) | `simulation_config.json` |
| Turnout (crew mobilisation) time | 2 min, added to every route time | `simulation_config.json` |
| Vehicle speeds by road class | motorway 50, trunk 35, primary 28, secondary 24, tertiary 20, unclassified 16, residential 14, living street / service 10 km/h | `routing/graph.py` |
| Citywide congestion | ×1.0 / ×1.1 / ×1.3 for road level none / light / heavy | `simulation_config.json` |
| Waterlogging | ×3 travel time on edges within a 300–700 m zone; severity ≥ 2 flood incidents create their own 450 m zone | config + profiles |
| Closures | 0 / 6 / 18 random major-road segments; earthquakes close up to 3 nearby segments (never the incident's own access edge) | generator |
| Units per base | scarce / normal / ample ranges (for example 1–2 / 2–3 / 3–5 ambulances per hospital) | `supply_levels` |
| Unavailable units | 15 % / 10 % / 5 % (scarce / normal / ample) | `supply_levels` |
| Capabilities | ALS 45 %; fire ladder 30 %, hazmat 20 %; rescue confined-space 35 %, water-rescue 45 %, collapse-search 40 % | `capability_rates` |
| Rescue team size | 5 or 10 persons (50 / 50) | `capability_rates` |
| Service time on scene | medical 25, accident 40, fire 60, manhole 60, flood 90, earthquake 180 min | `incident_profiles.json` |
| Busy interval of a unit | `[t_report, t_report + turnout + travel + service + return travel]`. The unit is assumed to return to base. | `csp/builder.py` |
| Dispatch cost | ambulance 10 + 1/km, fire 25 + 2/km, rescue 15 + 1.5/km (abstract cost units) | `costs` |
| Budget | none unless set per scenario | generate form |
| Incident mix | medical 32 %, accident 24 %, fire 16 %, flood 12 %, manhole 8 %, earthquake 8 %; severity 1/2/3 = 45/38/17 % | `simulation_config.json` |
| Arrival span | small 45, medium 120, large 240 simulation minutes | `scales` |

All randomness comes from `random.Random(seed)` in a fixed order, so the same parameters and seed always reproduce the same scenario. This is verified by `test_generation_is_reproducible`.
