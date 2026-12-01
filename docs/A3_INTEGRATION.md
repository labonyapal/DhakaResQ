# Assignment 3 – Integrated Emergency Simulation

Assignment 3 has two modes, selected with the tabs on the `/a3` page:

1. **Standalone Routing Simulation** (`/a3`): the original adversarial game console, unchanged.
   Pick a source and destination, or use the defaults.
2. **Integrated Emergency Simulation** (`/a3?mode=integrated`): vehicles and emergencies come from
   the **Assignment 2 allocation results**. The user picks an emergency, never coordinates.

## Protected: Assignment 2 is read-only

No Assignment 2 file was modified by the integration. These files are **protected / read-only**
for Assignment 3 work:

| Area | Protected files |
|---|---|
| Backend CSP | `backend/app/csp/*` (AC-3, backtracking + FC/MRV/degree/LCV, CBJ, Min-Conflicts, builder, model, validator, analysis) |
| Backend routing | `backend/app/routing/*` |
| Backend simulation | `backend/app/simulation/*` |
| Backend services | `backend/app/services/{allocation_service,allocation_state,inventory_service,routing_service,scenario_service}.py` |
| Backend API | `backend/app/api/{allocation,inventory,routing,scenarios}.py` |
| Backend models / schemas / DB | `backend/app/models/entities.py`, `backend/app/schemas/api.py`, `backend/app/database/*` |
| Shared backend | `backend/app/main.py`, `backend/app/config.py` |
| Frontend A2 | `frontend/src/pages/*`, `frontend/src/features/allocation/*`, `frontend/src/features/comparison/*`, `frontend/src/features/IncidentDetailPanel.tsx`, `frontend/src/features/NoScenario.tsx`, `frontend/src/map/DhakaMap.tsx`, `frontend/src/services/api.ts`, `frontend/src/types/{api,labels}.ts` |
| Shared frontend | `frontend/src/App.tsx`, `frontend/src/components/*`, `frontend/src/hooks/*`, `frontend/src/mode/*` |
| Data | `data/seed_data/*`, `data/scenarios/*` |

To confirm they are unchanged against the last commit:

```
git diff --stat HEAD -- backend/app/csp backend/app/routing backend/app/simulation \
  backend/app/services/allocation_service.py backend/app/services/allocation_state.py \
  backend/app/services/inventory_service.py backend/app/services/routing_service.py \
  backend/app/services/scenario_service.py backend/app/api/allocation.py \
  backend/app/api/inventory.py backend/app/api/routing.py backend/app/api/scenarios.py \
  backend/app/models/entities.py backend/app/schemas/api.py backend/app/database \
  backend/app/main.py backend/app/config.py frontend/src/pages frontend/src/features/allocation \
  frontend/src/features/comparison frontend/src/features/IncidentDetailPanel.tsx \
  frontend/src/features/NoScenario.tsx frontend/src/map/DhakaMap.tsx frontend/src/services/api.ts \
  frontend/src/types/api.ts frontend/src/types/labels.ts frontend/src/App.tsx \
  frontend/src/components frontend/src/hooks frontend/src/mode data/seed_data data/scenarios
```

(no output = nothing changed).

## How integrated mode works

```
A2 allocation (committed runs, or one stored run)          read-only SELECTs
  └─ emergency → slot → assigned unit
       source      = unit's base road vertex   (ResourceBase.node_id)
       destination = incident road vertex      (Incident.node_id)
           │   (A3's "full" graph uses the same vertex ids as A2's road graph: no re-snapping)
           ▼
A3 adversarial game, unchanged rules and algorithms
  · A2 scenario road closures start closed (public knowledge, not a disruption)
  · MAX (coordinator) moves first, so the Disruption Agent acts only after execution begins
  · MIN blocks roads, adds congestion/waterlogging, sends misleading reports
  · MAX reroutes with Minimax / Alpha-Beta / MCTS (one run per algorithm, same seed)
           ▼
Completion check against A2's response window
  delay     = A3 arrival − A3 no-disruption arrival   (same seed, same road model)
  projected = A2 planned arrival + delay
  served  : reached and projected ≤ window
  late    : reached and projected > window
  failed  : no route remained / turn limit
           ▼  (late or failed)
Reassignment check with A2's UNCHANGED CSP pipeline, in memory
  build_problem → AC-3 → backtracking | CBJ | Min-Conflicts → validator   (run_pipeline)
  · variables  : only the failed slot(s) of this emergency, with A2's slot ids
  · units      : A2 unit records; the failed unit and every unit busy in the chosen allocation are unavailable
  · roads      : A2 road conditions + closures the coordinator learned during the episode
  · result     : a RECOMMENDATION. Never persisted, never committed.
```

**Why a delay is used instead of raw A3 minutes.** A2 and A3 use different travel-time
models: A3 adds simulated congestion, waterlogging and damage to every road. Even with no
disruption, A3's arrival time is longer than A2's plan. Comparing raw A3 minutes with A2's
window would flag vehicles as late because of the modelling gap, not because of the adversary.
The delay measured against A3's own no-disruption run isolates the adversary's effect.

**Storage.** Integrated runs are stored in Assignment 3's `a3_runs` table with
`kind = "integrated"`. Nothing is written to `scenarios`, `incidents`, `resources`,
`road_conditions`, `experiment_runs`, `assignments`, `event_log` or `resource_bases`.
`tests/test_a3_integration.py` checks this by comparing the contents of every A2 table before
and after an integrated run.

## API (all under `/api/a3/integrated`)

| Method | Path | Purpose |
|---|---|---|
| GET | `/sources` | A2 scenarios with their stored and committed runs |
| GET | `/scenarios/{id}/allocations?run_id=` | Emergencies with assigned units (committed by default) |
| POST | `/roads` | Map layer for one assigned vehicle |
| POST | `/simulate` | Run the game for an emergency's vehicles; compare algorithms; reassignment check |

The `/simulate` request has no source or destination field. Both are always taken from the A2
allocation. A unit that is not assigned to the emergency is refused with HTTP 422.

## Files

New: `backend/app/services/integration_service.py`, `backend/app/schemas/integration.py`,
`backend/tests/test_a3_integration.py`,
`frontend/src/features/assignment3/IntegratedSimulationPage.tsx`,
`frontend/src/features/assignment3/integratedModel.ts` (marker / replay helpers),
`frontend/src/features/assignment3/integrated.test.tsx`, this document.

`frontend/src/map/AdversarialMap.tsx` gained an optional `children` slot for extra map layers.
The standalone mode passes none, so its map is unchanged.

## Using integrated mode

* **Now simulating bar** (sticky): names the A2 scenario, the allocation (committed or run #),
  the emergency, the allocated resource, its slot, its base, and both coordinates. ◀ / ▶ and the
  dropdowns switch to another emergency or another allocated resource. Results already computed
  are kept, so switching back is instant.
* **Playback**: the simulation plays turn by turn when opened (pause, step, speed 0.5×–4×).
* **Map markers**: numbered circles **D1, D2, …** mark every place the Disruption Agent (MIN)
  acted. Red = road blocked, orange = congestion or waterlogging changed, pink = false report.
  The disruption of the current step is enlarged, its road is highlighted and labelled
  "MIN disrupting here". Blue dots mark where the coordinator rerouted. Small dark-red dots are
  the Assignment 2 closures that existed before dispatch.
* **Where MIN disrupted** panel: every disruption with road name, coordinates, layer changed
  (physical vs misinformation) and before/after values. "Show on map" jumps the replay to that
  turn and flies the map there.

Modified (Assignment 3 only): `backend/app/api/adversarial.py` (4 routes added),
`frontend/src/features/assignment3/A3GamePage.tsx` (mode tabs; the standalone console moved into
`StandaloneRoutingSimulation` with its code unchanged; replay helpers exported),
`frontend/src/features/assignment3/A3BenchmarksPage.tsx` (summary text for integrated runs),
`frontend/src/services/a3api.ts`, `frontend/src/types/a3.ts`.
