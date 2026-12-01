# Dhaka Emergency Response Coordination & Resource Allocation System

The project contains **two clearly separated assignments** that share the Dhaka OpenStreetMap road network:

| Mode | What it is | How to reach it |
|---|---|---|
| **Assignment 2 – CSP Resource Allocation** (**default**) | Allocation of ambulances, fire units and rescue teams with AC-3, Backtracking, CBJ and Min-Conflicts | The app always starts here |
| **Assignment 3 – Adversarial Emergency Routing** (optional) | Two-player game: Emergency Coordinator (MAX) vs Disruption Agent (MIN), solved with **Minimax, Alpha-Beta and MCTS** | Press **Activate Assignment 3** in the header; **Return to Assignment 2** goes back |

The header badge always shows the running mode. Assignment 3 has its own game logic, algorithms, API (`/api/a3`), table
(`a3_runs`, created on first use), data (`data/benchmarks`) and results (`docs/results_a3`). It never changes Assignment 2
data or results; a test checks this. Details: **[docs/ASSIGNMENT3.md](docs/ASSIGNMENT3.md)**.

## Assignment 2

This is an academic CSP-based decision-support simulator. It allocates ambulances, fire units and rescue teams to simultaneous simulated incidents across Dhaka, using **AC-3**, **Backtracking (forward checking)**, **Conflict-Directed Backjumping** and **Min-Conflicts** local search over a **159,843-node OpenStreetMap road network**.

> ⚠️ **SIMULATION ONLY.** This prototype is not a live dispatch service. It is not connected to any emergency agency and does not track real vehicles or traffic. All incidents, unit counts, road closures, waterlogging and congestion are generated simulation data. Road geometry is © OpenStreetMap contributors (ODbL).

| Part | Stack | Folder |
|---|---|---|
| Frontend | React 19 + TypeScript + Vite 8 + Tailwind CSS 4 + React-Leaflet 5 + Recharts | `frontend/` |
| Backend | Python + FastAPI + Pydantic + SQLAlchemy 2 | `backend/` |
| Database | PostgreSQL 16 (Docker Compose). SQLite is accepted for tests/quick demos. | `docker-compose.yml` |
| Data | OSM Overpass extract, preprocessed graph, seed bases, editable profiles | `data/` |
| Docs | Plan, technical report, experiment results | `docs/` |

## Prerequisites

* Python ≥ 3.11 (developed on 3.15). SciPy and NumPy are **not** required.
* Node.js ≥ 20 (developed on 24) with npm
* Docker Desktop, used for PostgreSQL. A local PostgreSQL ≥ 14 also works.

## Quick start (Windows)

Once the prerequisites are installed and Docker Desktop is running, start everything with one command from the repo root:

```powershell
.\dev.cmd        # or: powershell -ExecutionPolicy Bypass -File .\dev.ps1
```

It starts PostgreSQL (`docker compose up -d db`) and waits until it is healthy. It then opens the backend (:8000) and the
frontend (:5173) in separate windows. Any part that is already running is skipped. On the first run it also creates
`backend/.venv` and runs `npm install`. To stop, close the two windows; `docker stop erc-postgres` stops the database.

## 1. Environment

```bash
cp .env.example .env          # repo root; edit the password
cp frontend/.env.example frontend/.env
```

`backend/app/config.py` reads `ERC_*` variables. The default `ERC_DATABASE_URL` is
`postgresql+psycopg://erc:erc_dev_password@localhost:5432/erc`, which matches the Compose defaults.

## 2. Database (PostgreSQL)

```bash
docker compose up -d db                       # starts postgres:16-alpine on :5432
docker compose ps                             # wait for "healthy"
```

The schema is created automatically, and the 48 resource bases are seeded, when the API starts.
To do it explicitly:

```bash
cd backend && python -m app.database.init_db
```

## 3. Backend

```bash
cd backend
python -m venv .venv                       # only once; skip it if backend/.venv already exists
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Without activating the venv on Windows, call its interpreter directly:
`.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`.

> **Windows with Application Control / Smart App Control:** the generated launcher executables (`pip.exe`, `uvicorn.exe`,
> `pytest.exe`) may be blocked ("An Application Control policy has blocked this file"). Always use the `python -m …` forms
> shown here; they run through the signed `python.exe` instead of the blocked launchers.

* Swagger / OpenAPI docs: http://localhost:8000/docs
* Health check: http://localhost:8000/api/health (reports 49,721 routing vertices)

## 4. Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173  (proxies /api → :8000)
npm run build        # type-check + production build into dist/
```

## 5. Tests

```bash
cd backend && python -m pytest -q          # 92 tests: 43 Assignment 2 (constraints, AC-3, BT/CBJ/MC, routing, API)
                                           #          + 49 Assignment 3 (game, Minimax/Alpha-Beta/MCTS, API, separation)
# The same suite against PostgreSQL (use an EMPTY database):
docker exec erc-postgres psql -U erc -d erc -c "CREATE DATABASE erc_test;"
ERC_TEST_DATABASE_URL=postgresql+psycopg://erc:erc_dev_password@localhost:5432/erc_test python -m pytest -q

cd frontend && npm test                    # Vitest + React Testing Library (12 tests, incl. mode switch)
```

## 6. Reproducing the experiments

```bash
cd backend
python -m app.simulation.experiments            # 6 scenarios × 3 algorithms × 3 seeds (≈10–15 min)
python -m app.simulation.experiments --quick    # smaller suite
```

Outputs go to `docs/results/` (`experiments.json`, `results.md`, `chart_*.svg`). Every run is also stored in the
`experiment_runs` table and visible on the **Algorithm comparison** page (choose its batch id).

## 7. Demo walkthrough (about 5 minutes)

1. **Allocation & CSP → Scenario**: choose *Small*, seed 42, supply *Normal*, roads *Heavy*, then **Generate scenario**.
2. **Incident map**: shows incidents coloured by priority, H/F/R bases, the routing-graph overlay, red dashed closures and blue waterlogging zones. Click an incident → **Show candidates & route feasibility** to see why each unit is or is not eligible. Clearing a closure in the side panel changes routing for the next run.
3. **Allocation & CSP → Run AC-3**: shows domain sizes before/after, values removed, wipeouts and the propagation log.
4. **Solve**: run Backtracking, then CBJ, then Min-Conflicts. Each result shows validation (0 hard violations), served/unmet slots with reasons, and search statistics (backtracks, backjumps, restarts…). **Commit allocation** re-validates the run server-side and marks the units *assigned*. A second commit of the same run is refused.
5. **Dispatch routes**: pick a slot to see the selected road route, the alternate route, the blocked free-flow route (if any), ETA and the reason for selection.
6. **Algorithm comparison**: seeds `1,2,3` → **Run comparison** produces side-by-side charts (mean ± SD) and a table.
7. **Reset scenario** restores the initial unit states for a fresh experiment. Try *Large* + *Scarce* for an over-subscribed case.

## Assignment 3 – Adversarial Emergency Routing (optional mode)

Start the backend and frontend as above, open http://localhost:5173 (Assignment 2 opens), then press
**Activate Assignment 3**. Its pages are:

1. **Adversarial game.** Choose the road network, scenario A–I, algorithm, search depth, MCTS rollouts, seed, Disruption
   Agent policy and the source/destination. Then press **Run adversarial episode**.
   * By default the network is the **full Dhaka OSM graph** (49,721 vertices / 64,951 segments). Benchmark subsets are
     clearly labelled as subsets.
   * The map shows source, destination, vehicle, the selected route, alternatives, the driven path, blocked, disrupted
     and misreported roads, and condition colours.
   * Toggle **Actual state / Reported state** to compare the two road states, and click any road to inspect it.
   * The replay slider steps through every MAX/MIN turn. The before/after table compares the no-disruption baseline
     with the adversarial run.
2. **Search lab.** Runs Minimax, Alpha-Beta and MCTS on the *same* decision, with the same depth, action order and
   evaluation. It shows:
   * nodes visited, expanded and pruned, pruning %, and runtime;
   * whether Minimax and Alpha-Beta agree on value and action;
   * MCTS at several rollout budgets × seeds: value, stability and agreement with Minimax.
3. **Benchmarks.** Shows **PRECOMPUTED** measured results: performance vs network size (200 → 49,721 nodes), Minimax vs
   Alpha-Beta by depth, MCTS budgets, and the scenario comparison. A separate table lists **LIVE** runs.

Regenerate the precomputed benchmarks (≈ 10–15 min; the quick suite writes separate `*_quick` files):

```bash
cd backend
python -m app.experiments.benchmark            # → data/benchmarks/results/a3_benchmarks.json, docs/results_a3/results.md
python -m app.experiments.benchmark --quick    # small smoke suite
```

All Assignment 3 road attributes (congestion, waterlogging, damage, safety, blockage) are **simulated**. OSM provides
road geometry only, not live traffic.

## Repository layout

```
frontend/src/{components,pages,features,hooks,services,types,map}       Assignment 2 UI
frontend/src/{mode,features/assignment3,charts}, map/AdversarialMap.tsx   Assignment 3 UI + mode switch
backend/app/{api,models,schemas,services,csp,routing,simulation,database}  Assignment 2 (+ shared infra)
backend/app/{graph,disruption,search,experiments}                         Assignment 3 game + algorithms
backend/app/{api/adversarial,services/adversarial_service,...}.py          Assignment 3 API (/api/a3)
backend/tests                                                             test_a3_* = Assignment 3
data/benchmarks   graphs/ (benchmark subsets of the OSM graph), results/ (precomputed, measured)
data/osm          dhaka_raw.json (Overpass), dhaka_facilities_raw.json, dhaka_graph.json.gz
data/seed_data    bases.json, incident_profiles.json, simulation_config.json  (editable)
data/scenarios    scenarios saved from the UI / API (loadable)
docs              PLAN.md, REPORT.md, DATA.md, results/   (Assignment 2)
docs              ASSIGNMENT3.md, results_a3/              (Assignment 3)
WORK_LOG.txt      what was done for Assignment 2 and Assignment 3
```

## Rebuilding the OSM-derived data (optional)

The preprocessed files are already included. To regenerate them, re-download with the Overpass queries in
`docs/DATA.md`, then run:

```bash
cd backend
python -m app.routing.graph_builder        # → data/osm/dhaka_graph.json.gz
python -m app.simulation.bases_builder     # → data/seed_data/bases.json
```

## Notes

* No secrets are committed; `.env` is git-ignored.
* SciPy is intentionally not used. On the development machine, Windows Application Control blocked SciPy's compiled
  extensions, so routing uses a pure-Python binary-heap Dijkstra on the contracted graph (≈0.05–0.1 s per search).
