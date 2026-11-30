# Implementation Plan

This plan was written before implementation, as Section 16 of the brief requires. It covers the architecture, the data model, the CSP representation, API boundaries and milestones.

## 1. Architecture

```
React + TS + Vite + Tailwind + React-Leaflet (frontend/)
        │  REST/JSON (fetch)
FastAPI (backend/app)
  api/         thin routers: validation (Pydantic), HTTP errors
  services/    orchestration: scenarios, incidents, resources, allocation, experiments
  routing/     OSM graph loading, spatial index, Dijkstra, road conditions, alternates
  csp/         pure-Python CSP core (no DB, no HTTP): model, builder, AC-3, BT, CBJ,
               Min-Conflicts, validator, metrics
  simulation/  incident profiles, seeded scenario generator, experiment CLI
  models/      SQLAlchemy ORM entities
  database/    engine/session, schema creation, seed bases
PostgreSQL     (docker-compose); SQLite URL supported for tests / quick local runs
data/osm       raw Overpass extract + preprocessed routing graph (159k OSM nodes)
```

The **routing ↔ allocation boundary**: routing produces a travel-time/distance table
`travel(base → incident)` under the scenario's road conditions. The CSP builder consumes
that table as data; the CSP never touches the graph.

## 2. Data model (relational)

`ResourceBase` (hospital / fire_station / rescue_base, from OSM or simulated),
`Scenario` (seed, config), `Resource` (unit per scenario, type, base, capabilities, capacity,
team size, state), `Incident` (code, category, severity, priority, location, sim time,
requirements JSON, status), `RoadCondition` (closure / waterlogging / congestion over edge ids),
`ExperimentRun` (algorithm, seed, params, metrics, AC-3 log, environment),
`Assignment` (run, slot, resource codes, travel, reason), `EventLog`.

## 3. CSP representation (one representation used everywhere)

* **Variables** – one slot variable `X(i,k)` per incident `i` and required resource slot `k`.
* **Values** – a tuple of resource unit codes. A singleton is a normal assignment. A pair of
  5-person rescue teams is a *joint deployment* value for a 10-person slot. `()` is
  **UNASSIGNED (⊥)**.
* **Domains** – unary constraints (type, capability, capacity/team size, availability, road
  accessibility, travel-time deadline) are applied when domains are built. Every elimination is
  counted by reason, so the system can explain why a slot cannot be served. ⊥ is appended for
  partial allocation.
* **Binary constraints** – (a) *no-overlap*: two values that share a unit with overlapping busy
  intervals conflict. This also covers distinctness within one incident. (b) *priority
  precedence*: a lower-ranked slot may not take a unit that a higher-ranked slot could use, in an
  overlapping interval, while that higher-ranked slot is ⊥. This constraint means ⊥ is no longer
  a universal support, so AC-3 prunes for real.
* **Global constraint** – the optional budget `Σ cost ≤ B`, checked during search and by the validator.
* **Objective (soft)** – lexicographic: minimise unmet super-emergency slots, then emergency slots,
  then less-urgent slots (weights are computed so that the order is exact), then total travel time.
  This makes the problem a weighted partial CSP. Backtracking and CBJ solve it with
  branch-and-bound. Min-Conflicts treats hard violations as conflicts and ⊥ as a penalty.

## 4. API boundaries

Scenarios (generate/load/reset/list), incidents (CRUD, close, filter), resources (list/update),
network (meta, road layer), routing (route + alternate, candidates), CSP (AC-3, solve, compare),
runs (history, detail, commit), dashboard (summary, events). OpenAPI is served at `/docs`.

## 5. Milestones

1. OSM extraction and preprocessing; graph loading; Dijkstra; snapping. *(verify: node counts, route sanity)*
2. CSP core (model, builder, AC-3, BT, CBJ, MC, validator) plus pytest on hand-made examples.
3. Persistence, scenario generator, services, REST API plus API tests.
4. Frontend: layout, dashboard, map, incidents, resources, allocation, comparison, dispatch.
5. Experiments CLI → results tables/charts → technical report; README.
