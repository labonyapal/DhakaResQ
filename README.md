<div align="center">

# 🚑 DhakaResQ

### Emergency Response Coordination & Resource Allocation for Dhaka

**Constraint satisfaction and adversarial search on a real 159,843-node OpenStreetMap road network**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Tests](https://img.shields.io/badge/backend%20tests-108%20passing-brightgreen)

*4111 · Artificial Intelligence Lab · University of Dhaka*

</div>

---

> [!WARNING]
> **Simulation only.** DhakaResQ is an academic decision-support prototype. It is **not** connected to any emergency
> service and does not track real vehicles or traffic. All incidents, unit counts, closures, waterlogging and
> congestion are generated simulation data. Road geometry © OpenStreetMap contributors (ODbL).

## Table of contents

- [Overview](#overview)
- [Screenshots](#screenshots)
- [Features](#features)
- [Architecture](#architecture)
- [Getting started](#getting-started)
- [Usage walkthrough](#usage-walkthrough)
- [Testing](#testing)
- [Reproducing the experiments](#reproducing-the-experiments)
- [Key results](#key-results)
- [API reference](#api-reference)
- [Project structure](#project-structure)
- [Documentation](#documentation)
- [Limitations](#limitations)

## Overview

DhakaResQ answers two questions an emergency coordinator in Dhaka faces:

1. **Who goes where?** Assign ambulances, fire units and rescue teams to many simultaneous incidents, respecting
   capability, capacity, response-time windows and road conditions. This is modelled as a **Constraint Satisfaction
   Problem** (Assignment 2).
2. **How do they get there when the city fights back?** Route a dispatched vehicle while a *Disruption Agent* blocks
   roads, worsens congestion and waterlogging, and spreads false reports. This is modelled as a **two-player
   zero-sum game** (Assignment 3).

The two assignments are two **separate modes** of one application and share the same road network.

| Mode | Problem | Algorithms | How to open it |
|---|---|---|---|
| **Assignment 2: CSP Resource Allocation** *(default)* | Allocate units to incidents | AC-3, Backtracking (FC + MRV/degree/LCV), Conflict-Directed Backjumping, Min-Conflicts | Opens on startup |
| **Assignment 3: Adversarial Emergency Routing** | Coordinator (MAX) vs Disruption Agent (MIN) | Minimax, Alpha-Beta pruning, Monte Carlo Tree Search | **Activate Assignment 3** in the header |

Assignment 3 has its own API (`/api/a3`), table (`a3_runs`), data and results. It **never** writes Assignment 2 data,
and a test checks this.

## Screenshots

<table>
<tr>
<td width="50%">

**Operations dashboard (Assignment 2)**<br/>
Live incident, resource and allocation overview for a generated scenario.

<img src="docs/screenshots/a2-operations-dashboard.png" alt="Assignment 2 operations dashboard" />

</td>
<td width="50%">

**Adversarial game console (Assignment 3)**<br/>
The full 49,721-vertex Dhaka graph, road conditions, and the route driven under combined disruptions.

<img src="docs/screenshots/a3-game-console.png" alt="Assignment 3 adversarial game console" />

</td>
</tr>
</table>

**Integrated emergency simulation:** an ambulance allocated by the Assignment 2 CSP is driven to its incident while
the Disruption Agent acts. Markers **D1–D4** show each disruption (blocked roads, false congestion reports, added
waterlogging), and the coordinator reroutes with Alpha-Beta.

<p align="center">
  <img src="docs/screenshots/a3-integrated-simulation.png" alt="Integrated emergency simulation" width="90%" />
</p>

<details>
<summary><b>More screenshots: Search lab and Benchmarks</b></summary>
<br/>

**Search lab.** Minimax, Alpha-Beta and MCTS on the same decision. Alpha-Beta returns the same value and action as
Minimax while visiting 78.9 % fewer nodes.

<p align="center"><img src="docs/screenshots/a3-search-lab.png" alt="Search lab" width="80%" /></p>

**Benchmarks.** Precomputed, measured results from a 200-vertex subset up to the full Dhaka network.

<p align="center"><img src="docs/screenshots/a3-benchmarks.png" alt="Benchmarks page" width="80%" /></p>

</details>

## Features

### Assignment 2: CSP Resource Allocation

- **Realistic road network.** A 159,843-node OSM extract of Dhaka, contracted to a 49,721-vertex routing graph and
  routed with a pure-Python binary-heap Dijkstra.
- **Scenario generator.** Small, medium and large scenarios with ample, normal or scarce supply, light or heavy road
  disruption, and a reproducible seed. There are 48 real hospital, fire-station and rescue bases.
- **Four solvers**, all under the same limits:
  - **AC-3** preprocessing, with domain sizes before and after and a propagation log
  - **Backtracking** with forward checking and MRV, degree and LCV heuristics
  - **Conflict-Directed Backjumping**
  - **Min-Conflicts** local search with restarts
- **Server-side validation.** Every result is checked for hard-constraint violations before it can be committed.
- **Dispatch routes.** Each slot shows the selected route, the alternate route, the blocked free-flow route, the ETA
  and the reason for the choice.
- **Algorithm comparison.** Multi-seed runs with mean ± SD charts and tables.

### Assignment 3: Adversarial Emergency Routing

- **Two-player game.** The Emergency Coordinator (MAX) picks routes. The Disruption Agent (MIN) blocks roads, adds
  congestion or waterlogging, and sends **misinformation**.
- **Actual vs reported state.** The coordinator searches on *reported* conditions. Driving a segment reveals its true
  state. Both layers can be shown on the map.
- **Three algorithms** share one game tree, action order and evaluation function: **Minimax**, **Alpha-Beta**
  (exact pruning accounting) and **MCTS** (seeded; selection, expansion, rollout, backpropagation).
- **Nine scenarios (A–I):** normal, heavy traffic, waterlogging, blockage, false congestion, false waterlogging,
  false safety, combined, and no disruption.
- **Integrated mode.** Vehicles and emergencies come straight from the committed Assignment 2 allocation. When a vehicle
  is late or fails, the system checks for a reassignment with the **unchanged** Assignment 2 CSP pipeline.
- **Search lab.** Compare the three algorithms side by side, sweep MCTS rollout budgets across seeds, and explore an
  **interactive search-tree visualization**.
- **Replay.** Step turn by turn through every MAX and MIN move, compared with a no-disruption baseline.

## Architecture

```mermaid
flowchart LR
    subgraph Frontend["Frontend · React 19 + Vite"]
        A2UI["A2 pages<br/>dashboard · map · allocation · dispatch · comparison"]
        A3UI["A3 pages<br/>game console · integrated · search lab · benchmarks"]
    end

    subgraph Backend["Backend · FastAPI"]
        API2["/api/*<br/>scenarios · inventory · routing · allocation"]
        API3["/api/a3/*<br/>episodes · decisions · integrated · benchmarks"]
        CSP["csp/<br/>AC-3 · BT · CBJ · Min-Conflicts · validator"]
        SEARCH["search/<br/>Minimax · Alpha-Beta · MCTS · trace"]
        ROUTE["routing/<br/>OSM graph · Dijkstra"]
    end

    DB[("PostgreSQL 16")]
    OSM[["data/osm<br/>dhaka_graph.json.gz"]]

    A2UI --> API2
    A3UI --> API3
    API2 --> CSP --> ROUTE
    API3 --> SEARCH --> ROUTE
    API3 -. "read-only: committed allocations,<br/>reassignment check" .-> CSP
    ROUTE --> OSM
    API2 --> DB
    API3 --> DB
```

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS 4, React-Leaflet 5, Recharts |
| Backend | Python 3.11+, FastAPI, Pydantic 2, SQLAlchemy 2 |
| Database | PostgreSQL 16 through Docker Compose (SQLite works for tests and quick demos) |
| Data | OpenStreetMap Overpass extract, a preprocessed routing graph, editable seed data |

## Getting started

### Prerequisites

| Tool | Version | Notes |
|---|---|---|
| Python | ≥ 3.11 | Developed on 3.15. NumPy and SciPy are **not** needed. |
| Node.js | ≥ 20 | Developed on 24, with npm |
| Docker Desktop | any recent version | Runs PostgreSQL. A local PostgreSQL ≥ 14 also works. |

### Quick start (Windows, one command)

With Docker Desktop running, run this from the repository root:

```powershell
.\dev.cmd        # or: powershell -ExecutionPolicy Bypass -File .\dev.ps1
```

The script:

1. starts PostgreSQL and waits until it is healthy;
2. on the first run, creates `backend/.venv` and runs `npm install`;
3. opens the **backend** (http://localhost:8000) and the **frontend** (http://localhost:5173) in separate windows.

Parts that are already running are skipped. To stop, close the two windows; `docker stop erc-postgres` stops the
database.

### Manual setup

<details>
<summary><b>1 · Environment</b></summary>

```bash
cp .env.example .env                    # edit the database password
cp frontend/.env.example frontend/.env
```

`backend/app/config.py` reads `ERC_*` variables. The default `ERC_DATABASE_URL` is
`postgresql+psycopg://erc:erc_dev_password@localhost:5432/erc`, which matches the Compose defaults.
</details>

<details>
<summary><b>2 · Database</b></summary>

```bash
docker compose up -d db      # postgres:16-alpine on :5432
docker compose ps            # wait for "healthy"
```

The schema is created and the 48 bases are seeded automatically when the API starts. To do it explicitly, run
`cd backend && python -m app.database.init_db`.
</details>

<details>
<summary><b>3 · Backend</b></summary>

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

- Swagger UI: http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

> [!TIP]
> **Windows Smart App Control / Application Control** may block generated launchers such as `pip.exe`,
> `uvicorn.exe` and `pytest.exe`. Use the `python -m …` forms shown above; they run through the signed `python.exe`.
</details>

<details>
<summary><b>4 · Frontend</b></summary>

```bash
cd frontend
npm install
npm run dev       # http://localhost:5173  (proxies /api → :8000)
npm run build     # type-check + production build
```
</details>

## Usage walkthrough

### Assignment 2 (about 5 minutes)

1. **Allocation & CSP → Scenario.** Choose *Small*, seed 42, supply *Normal*, roads *Heavy*, then **Generate scenario**.
2. **Incident map.** Incidents are coloured by priority, with H/F/R bases, closures and waterlogging zones. Click an
   incident, then **Show candidates & route feasibility**.
3. **Run AC-3.** Inspect the domain reduction, removed values and wipeouts.
4. **Solve** with Backtracking, CBJ and Min-Conflicts, then **Commit allocation**. The commit is re-validated on the
   server and cannot be repeated.
5. **Dispatch routes.** Review the chosen route, the alternate route and the ETA for each slot.
6. **Algorithm comparison.** Run seeds `1,2,3` to get side-by-side charts.

### Assignment 3

Press **Activate Assignment 3** in the header. **Return to Assignment 2** switches back.

| Page | What to do |
|---|---|
| **Adversarial game → Standalone** | Choose a network, a scenario (A–I), an algorithm, depth, rollouts and a MIN policy. Pick a source and destination, then click **Run adversarial episode**. Toggle *Actual / Reported state* and replay the turns. |
| **Adversarial game → Integrated** | Choose a committed Assignment 2 allocation and an emergency. The assigned vehicle is simulated with every algorithm, with a completion check and a reassignment check. |
| **Search lab** | Run Minimax, Alpha-Beta and MCTS on one decision. Compare node counts, pruning and runtime, and explore the search tree. |
| **Benchmarks** | Precomputed measured results by network size, depth, MCTS budget and scenario, plus a list of live runs. |

## Testing

```bash
# Backend: 108 tests (CSP, routing, API, game rules, search algorithms, tracing, integration, mode separation)
cd backend && python -m pytest -q

# Same suite against PostgreSQL (use an EMPTY database)
docker exec erc-postgres psql -U erc -d erc -c "CREATE DATABASE erc_test;"
ERC_TEST_DATABASE_URL=postgresql+psycopg://erc:erc_dev_password@localhost:5432/erc_test python -m pytest -q

# Frontend: Vitest + React Testing Library
cd frontend && npm test
```

Among other properties, the tests check that:

- Alpha-Beta always returns the same value and action as Minimax;
- MCTS is reproducible for a given seed;
- blocked roads are never traversed;
- actual and reported states stay separate;
- Assignment 2 tables are **unchanged** after Assignment 3 runs.

## Reproducing the experiments

```bash
cd backend

# Assignment 2: 6 scenarios × 3 algorithms × 3 seeds (≈ 10–15 min)
python -m app.simulation.experiments            # → docs/results/
python -m app.simulation.experiments --quick

# Assignment 3: network sizes, depths, MCTS budgets, scenarios A–I (≈ 10 min)
python -m app.experiments.benchmark             # → data/benchmarks/results/, docs/results_a3/
python -m app.experiments.benchmark --quick
```

## Key results

<details open>
<summary><b>Assignment 3: Minimax vs Alpha-Beta on the full Dhaka graph</b></summary>

| Depth | Nodes visited (Minimax → Alpha-Beta) | Reduction | Runtime (Minimax → Alpha-Beta) |
|---:|---|---:|---|
| 2 | 31 → 18 | 43 % | — |
| 3 | 87 → 35 | 59 % | — |
| 4 | 854 → 217 | 74 % | 3.9 s → 1.0 s |
| 5 | 2,191 → 404 | **81 %** | 7.2 s → 1.4 s |

- Alpha-Beta returned the **same minimax value in every run**.
- MCTS decision quality rises with the rollout budget. On bench-1000 it chose the minimax-optimal action in 40 % of
  runs at 50 rollouts and in 100 % at 400.
- Physical disruptions raised actual cost by up to **+38.9 %** (scenario D, blockage) over the no-disruption baseline.
- Misinformation creates a measurable gap between the cost the coordinator **estimated** and the **actual** cost.

</details>

<details>
<summary><b>Assignment 2: CSP solver comparison</b></summary>

All three solvers produced validated allocations with **0 hard-constraint violations**. CBJ needed far fewer
backtracks than plain backtracking (for example 8,952 vs 114,944 on *large-scarce*) and was the fastest solver on the
large scenarios. Min-Conflicts was fastest on small scenarios but reached the 10 s limit on large ones.

<p align="center">
  <img src="docs/results/chart_solver_ms.svg" alt="Solver time by scenario" width="48%" />
  <img src="docs/results/chart_incidents_fully_served_pct.svg" alt="Incidents fully served" width="48%" />
</p>

Full tables: [`docs/results/results.md`](docs/results/results.md)

</details>

## API reference

Interactive documentation is available at **http://localhost:8000/docs** once the backend is running.

| Area | Prefix | Main endpoints |
|---|---|---|
| Scenarios | `/api/scenarios` | `generate`, `load`, `reset`, `export`, `summary` |
| Inventory | `/api/...` | incidents (CRUD, close), resources |
| Routing | `/api/network`, `/api/scenarios/{id}/route` | network meta and roads, road conditions, route, candidates |
| Allocation | `/api/scenarios/{id}/{ac3,solve,compare}`, `/api/runs` | AC-3, solve, compare, commit, batch aggregate |
| Adversarial | `/api/a3` | `meta`, `snap`, `episodes`, `decisions`, `runs`, `benchmarks` |
| Integrated | `/api/a3/integrated` | `sources`, `scenarios/{id}/allocations`, `roads`, `simulate` |

## Project structure

```
emergency-response-system/
├── backend/
│   ├── app/
│   │   ├── api/            REST routers (A2 + /api/a3)
│   │   ├── csp/            AC-3, backtracking, CBJ, min-conflicts, validator
│   │   ├── routing/        OSM graph builder, Dijkstra
│   │   ├── search/         Minimax, Alpha-Beta, MCTS, game model, trace
│   │   ├── disruption/     Disruption Agent actions, policies, scenarios A–I
│   │   ├── services/       business logic (allocation, adversarial, integration…)
│   │   ├── simulation/     scenario generator, A2 experiments
│   │   ├── experiments/    A3 benchmarks
│   │   └── database/ models/ schemas/
│   └── tests/              pytest suite (test_a3_* = Assignment 3)
├── frontend/src/
│   ├── pages/              A2 pages
│   ├── features/assignment3/   A3 pages, search-tree view
│   ├── map/                DhakaMap, AdversarialMap (Leaflet)
│   └── mode/               A2/A3 mode switch and gate
├── data/
│   ├── osm/                Overpass extract + preprocessed graph
│   ├── seed_data/          bases, incident profiles, simulation config
│   ├── scenarios/          saved scenarios
│   └── benchmarks/         graph subsets + precomputed results
├── docs/                   design docs, reports, results, screenshots
├── docker-compose.yml
└── dev.ps1 / dev.cmd       one-command dev launcher
```

## Documentation

| Document | Contents |
|---|---|
| [`docs/PLAN.md`](docs/PLAN.md) | Assignment 2 design plan |
| [`docs/REPORT.md`](docs/REPORT.md) | Assignment 2 technical report |
| [`docs/DATA.md`](docs/DATA.md) | Data sources, Overpass queries, preprocessing |
| [`docs/ASSIGNMENT3.md`](docs/ASSIGNMENT3.md) | Game definition, objective function, algorithms, measured results |
| [`docs/A3_INTEGRATION.md`](docs/A3_INTEGRATION.md) | How integrated mode connects Assignment 2 and Assignment 3 |
| [`docs/results_a3/results.md`](docs/results_a3/results.md) | Full Assignment 3 benchmark tables |

### Rebuilding the OSM-derived data (optional)

The preprocessed files are already included. To regenerate them, download the data again with the queries in
[`docs/DATA.md`](docs/DATA.md), then run:

```bash
cd backend
python -m app.routing.graph_builder      # → data/osm/dhaka_graph.json.gz
python -m app.simulation.bases_builder   # → data/seed_data/bases.json
```

## Limitations

- **Simulated conditions.** Road attributes (congestion, waterlogging, damage, safety) are simulated and not
  calibrated to Dhaka data. OSM provides geometry only.
- **Coarse game moves.** A MAX move is a route choice followed by a fixed-length leg, which keeps the game tractable on
  49k vertices. Turn restrictions are ignored.
- **Pure Python.** Depth ≥ 6 on the full graph is slow, so a time limit is enforced. An incomplete search is reported
  as incomplete and no value is invented.
- **No SciPy.** Windows Application Control blocked SciPy's compiled extensions on the development machine, so routing
  uses a hand-written Dijkstra (≈ 0.05–0.1 s per search).

---

<div align="center">
<sub>Built for 4111 Artificial Intelligence Lab · University of Dhaka · Map data © OpenStreetMap contributors</sub>
</div>
