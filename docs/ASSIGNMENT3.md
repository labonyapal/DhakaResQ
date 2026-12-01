# Assignment 3 – Adversarial Emergency Routing (optional mode)

> **Simulation only.** Road geometry comes from OpenStreetMap (ODbL). Congestion, waterlogging, road damage, safety and
> blockages are **simulated**. OSM provides no live traffic or road-condition data, and nothing here is live.

Assignment 3 extends the Assignment 2 project as a **separate, optional mode**.

* **Startup:** the application always starts in Assignment 2 (CSP resource allocation).
* **Activation:** Assignment 3 is entered only through the **Activate Assignment 3** button.
* **Reuse:** Assignment 3 reuses the OSM road graph strictly read-only.
* **Separation:** it has its own game logic, algorithms, API (`/api/a3`), database table (`a3_runs`), data
  (`data/benchmarks`) and results (`docs/results_a3`).

---

## 1. Implementation plan (written before coding)

1. **Inspect Assignment 2.**
   * Routing graph: `app/routing/graph.py`, which has 49,721 contracted vertices built from 159,843 raw OSM nodes.
   * Routing: Dijkstra and alternate routes.
   * Services, React shell and UI primitives.
   * Reusable as-is: `RoadGraph`, its edge geometry, the speed table, the FastAPI app and DB engine, and the React UI
     kit.
2. **New backend packages**, kept separate from Assignment 2: `graph/`, `disruption/`, `search/` and `experiments/`.
   Each is listed in §8.
3. **Integration points**, the only Assignment 2 files touched:
   * `main.py` includes one extra router.
   * `App.tsx` adds the gated `/a3` routes.
   * `Layout.tsx` adds the mode indicator and the switch.
4. **Build order:** game model → algorithms → episodes → benchmark generator → API → frontend → tests → docs.
5. **Verification:**
   * The Assignment 2 test suite is unchanged and still passes.
   * A dedicated test checks that Assignment 2 results are identical before and after Assignment 3 runs.

## 2. Road attributes and the two road states

| attribute | range | direction |
|---|---|---|
| congestion | 0–100 | higher = worse traffic |
| waterlogging | 0–100 | higher = worse |
| damage | 0–100 | higher = worse road condition |
| safety | 0–100 | **higher = safer** |
| blocked | bool | closed, never traversable |

Distance is the **road-edge length** along the OSM geometry. Straight-line distance is used only as an admissible A*
heuristic.

**How the attributes are generated** (`graph/road_state.py`, seeded):

* Each road class has a base congestion level, plus Gaussian noise.
* Circular zones are added: traffic hot-spots, rain/waterlogging zones, damaged areas and low-safety pockets.
* The zones are placed in the experiment's operating area (the box around source and destination).

Five profiles exist: `normal`, `heavy_traffic`, `heavy_rain`, `unsafe` and `combined`.

**ACTUAL vs REPORTED state.**

* Each game state carries two separate copy-on-write override layers on top of the shared base: `act` (actual) and
  `rep` (reported).
* At the start every report is accurate.
* **Physical disruptions** change ACTUAL, and the new value is reported truthfully.
* **Misinformation** changes only REPORTED. It never writes to ACTUAL; this is enforced by tests.
* **Driving a segment reveals its true condition** to the coordinator.

## 3. Objective function (`graph/objective.py`)

For a segment with length `km` and its attributes:

```
cost(e) = w_d·km + w_c·km·c/100 + w_w·km·w/100 + w_r·km·d/100 + w_s·km·(100−s)/100 + w_t·minutes(e) [+ severe-safety penalty]
minutes(e) = km / free_flow_speed(class) · 60 · (1 + 1.0·c/100)(1 + 1.5·w/100)(1 + 0.5·d/100)
RouteCost(P) = Σ cost(e)          CoordinatorUtility(P) = −RouteCost(P)
```

**Default weights** (configurable in the UI and the API):

| Weight | Default | Applies to |
|---|---|---|
| `w_d` | 1.0 | distance |
| `w_c` | 1.0 | congestion |
| `w_w` | 1.5 | waterlogging |
| `w_r` | 1.0 | road damage |
| `w_s` | 1.0 | safety risk |
| `w_t` | 0.5 | per minute of travel time |

* **Normalisation:** each attribute is mapped to [0, 1] and multiplied by length, so every term is in km-equivalents.
* **Blocked segments:** a blocked segment has infinite cost, which makes blockage a hard constraint.
* **Severe safety risk** (safety < 25):
  * `penalty` policy (default): adds `4·w_s·km`;
  * `exclude` policy: treats the segment as blocked.

The **same function** is used by Minimax, Alpha-Beta and MCTS.

**Estimated vs actual utility.** Results report both:

* the **estimated** cost, i.e. what the coordinator believed from REPORTED information;
* the **actual** cost, measured on the ACTUAL state.

The coordinator's search never sees ACTUAL values.

## 4. Two-player game (`search/game.py`)

### Players

* **MAX – Emergency Coordinator** (ambulance or fire vehicle).
* **MIN – Disruption Agent.**
* They move alternately.

### State

* vehicle position and previous vertex;
* fixed source and destination;
* path driven so far;
* cost driven so far, both reported and actual;
* the `act` and `rep` layers;
* the current plan;
* player to move, ply and MAX-turn count;
* remaining disruption budget and remaining blocks;
* the last action.

### MAX actions

At the current intersection, MAX picks one **connected outgoing road segment**:

* It sees at most `max_branch` options (default 3), ordered by the reported cost-to-go found by reverse A*.
* U-turns are excluded unless they are the only option.
* The vehicle then drives one **leg** of at least `leg_m` metres along the cheapest reported route that starts with
  that segment. Legs are 600 m on the full graph and scaled down on subsets.

Each MAX action is labelled:

* `select_route`
* `continue`
* `reroute` – the best option no longer follows the plan;
* `alternative`
* `reach_destination`

### MIN actions

Only legal, state-changing actions are offered, restricted by the scenario.

| Action | Change | Target |
|---|---|---|
| increase congestion | +20 | the `n_targets` longest segments of the coordinator's best route ahead (within 2 legs) |
| increase waterlogging | +50 | same as above |
| decrease waterlogging | −40 | plan or alternatives |
| block road | closed | best route ahead; at most 2–3 per game |
| false congestion | **understate** on an alternative (e.g. actual 80 → reported 20), or **overstate** on the plan (actual 20 → reported 80) | a road stretch of ≤ 1 km |
| false waterlogging | understate (actual 70 → reported 30), or overstate | a road stretch of ≤ 1 km |
| false safety | an unsafe road (≤ 50) reported as safe (90) | a road stretch of ≤ 1 km |
| no disruption | nothing | — |

Misinformation targets include the distance-shortest "shortcut" and a penalty-method detour. Those routes usually
cross the bad roads that the coordinator was avoiding.

### Terminal states and depth

* A game ends when the destination is reached, when no feasible route remains, or when the MAX-turn limit is reached.
* The search **horizon** is the depth limit, counted in plies (MAX and MIN moves).

### Evaluation (shared by all algorithms)

```
U(s) = −(reported cost driven so far + exact cheapest REPORTED cost-to-go)
```

If the destination is unreachable, `U(s) = −(… + 1000)`.

* All searches run on `coordinator_view(state)`, whose actual layer is replaced by the reported one. The coordinator
  never uses information it does not have.

### Disruption Agent in a live episode

The real Disruption Agent knows the ACTUAL state and follows a configurable policy:

* **`greedy` (adversarial):** for each legal action, simulate the coordinator's remaining journey on its reported best
  routes (re-planning included), measure the cost on the ACTUAL state, and pick the action that hurts most. If nothing
  hurts, it takes no action.
* **`random`:** seeded uniform choice.

This is why misinformation can work: a lie that lures the coordinator onto a truly bad road scores highly. Inside the
coordinator's own tree, MIN is the worst case on reported information.

## 5. Algorithms

### Minimax (`search/minimax.py`)

* Genuine recursive depth-first search over the game tree, with MAX levels taking the max and MIN levels the min.
* Records:
  * **nodes visited**: every node reached, including leaves;
  * **nodes expanded**: nodes whose children were generated;
  * leaf evaluations;
  * maximum depth reached;
  * runtime;
  * selected action and value;
  * per-root-action values.
* Identity check (tested): `visited − 1 = children_generated`.

### Alpha-Beta (`search/alpha_beta.py`)

* Uses the same tree, the same deterministic action order and the same evaluation as Minimax, plus α/β bounds.
* **Branches pruned** counts the child subtrees actually skipped at each cut-off.
* **Pruning %** = pruned / generated branches.
* **Node reduction** is the measured reduction in visited nodes relative to Minimax.
* Identity check (tested): `visited − 1 = children_generated − pruned`.
* The root keeps the first strictly best action. It therefore returns **the same value and the same action** as
  Minimax; this is tested on grids and on real Dhaka subsets.

### MCTS (`search/mcts.py`)

UCT with the four phases:

1. **Selection:** UCT is computed from the perspective of the player to move. MAX nodes use reward `r`, MIN nodes use
   `1 − r`. C = 0.7.
2. **Expansion:** one untried legal action is added (seeded random choice).
3. **Rollout:** both agents are simulated. The coordinator plays its best option with probability 0.75 and a random one
   otherwise; the disruptor plays randomly. The rollout runs to a terminal state or the horizon, and is scored with
   the same evaluation function.
4. **Backpropagation:** visits, reward and utility are updated along the path.

Rewards and decisions:

* MAX's reward is `r = min(1, h_root / cost_from_root)`.
* The decision is the **most-visited root child**, never the last rollout.

Recorded statistics:

* rollouts, selections, expansions and back-propagations (each tested);
* nodes expanded and nodes visited;
* rollout steps;
* root visit counts;
* runtime.

Seeds make every run reproducible (tested).

## 6. Scenarios A–I (`disruption/scenarios.py`)

| | scenario | profile | MIN may use |
|---|---|---|---|
| A | Normal traffic | normal | congestion↑, block |
| B | Heavy traffic | heavy_traffic | congestion↑, block |
| C | Heavy rainfall / waterlogging | heavy_rain | waterlogging↑/↓ |
| D | Road blockage | normal | block (≤ 3) |
| E | False congestion information | heavy_traffic | false congestion |
| F | False waterlogging information | heavy_rain | false waterlogging |
| G | False road-safety information | unsafe | false safety |
| H | Combined disruptions | combined | all actions |
| I | No-disruption baseline | normal | none |

Every episode also replays its own **no-disruption baseline**: the same profile, seed, endpoints and algorithm, with
MIN never acting. This is the before/after comparison.

## 7. Network size and benchmark graphs

| graph | vertices | road segments | directed arcs | |
|---|---:|---:|---:|---|
| **full** | **49,721** | **64,951** | 120,206 | the full Dhaka OSM network (159,843 raw nodes) – default |
| bench-10000 | 10,189 | 13,178 | 23,560 | subset |
| bench-3000 | 3,021 | 3,883 | 6,457 | subset |
| bench-1000 | 1,016 | 1,335 | 2,183 | subset |
| bench-500 | 505 | 668 | 1,076 | subset |
| bench-200 | 201 | 268 | 419 | subset |

**How the subsets are made** (`graph/game_graph.py`):

* Each is a compact neighbourhood of central Dhaka, grown by road distance from a fixed seed point.
* It is restricted to its largest strongly connected component, so every vertex is mutually reachable.
* The vertex lists are stored in `data/benchmarks/graphs/`.
* Source and destination are a far-apart pair of junctions (double sweep).
* The subsets are **never** labelled as the full network.

**Which graph is used where:**

* The game console and the search lab default to the **full** graph.
* The subsets can be selected for faster interactive runs and are used for the size benchmarks.

## 8. Code map

```
backend/app/graph/        game_graph.py (full graph + subsets), road_state.py (attributes, ACTUAL/REPORTED),
                          objective.py (weights, cost), paths.py (A*, reverse A*)
backend/app/disruption/   actions.py, scenarios.py, policies.py
backend/app/search/       game.py, minimax.py, alpha_beta.py, mcts.py, engine.py, common.py
backend/app/experiments/  episode.py (live game loop + baseline), benchmark.py (precompute)
backend/app/services/adversarial_service.py · api/adversarial.py (/api/a3/*) · schemas/adversarial.py
backend/app/models/adversarial.py  (a3_runs, own metadata, created on first use)
backend/tests/test_a3_api.py, test_a3_game.py, test_a3_search.py, a3_helpers.py
frontend/src/mode/ (ModeContext, A3Gate) · features/assignment3/ · map/AdversarialMap.tsx · charts/A3Charts.tsx
frontend/src/services/a3api.ts · types/a3.ts
data/benchmarks/graphs/*.json · data/benchmarks/results/a3_benchmarks.json · docs/results_a3/results.md
```

### API (`/api/a3`)

| Endpoint | Purpose |
|---|---|
| `GET status` | which Assignment 3 resources are loaded |
| `GET meta` | graphs, scenarios, actions, default weights |
| `GET graphs/{name}/roads` | map layer with the simulated initial attributes |
| `POST snap` | snap a map click to an intersection |
| `POST episodes` | full game plus baseline; stored as a LIVE run |
| `POST decisions` | Minimax vs Alpha-Beta vs MCTS budgets × seeds on one decision; stored as LIVE |
| `GET runs`, `GET runs/{id}` | stored live runs |
| `GET benchmarks` | PRECOMPUTED results |

## 9. Frontend

* **Mode switch.** A header badge always shows the current mode.
  * The mode is not persisted, so a fresh load is always Assignment 2.
  * `/a3/*` pages are gated until the user presses **Activate Assignment 3**.
  * **Return to Assignment 2** switches back.
* **Adversarial game console:**
  * Dhaka map with roads coloured by condition: normal, congested, waterlogged, damaged, low-safety and blocked.
  * An **Actual / Reported** toggle; misreported segments are shown dashed in magenta.
  * Overlays: source, destination, vehicle, selected route, alternatives, driven path, disrupted segments, and the
    no-disruption baseline.
  * A turn-by-turn **replay slider**.
  * **Detail panels** for each MAX or MIN turn, showing the decision, statistics, root values, before/after
    attributes and the coordinator's response.
  * A **road inspector**: click a segment to see its actual vs reported values, whether the report is misleading, and
    its disruption history.
  * A **before/after** table and the turn log.
* **Search lab:**
  * Minimax vs Alpha-Beta: same-value and same-action checks, nodes visited, expanded and pruned, pruning %, runtime.
  * MCTS budgets × seeds: value vs rollouts, stability, agreement with Minimax, and root visit counts.
* **Benchmarks:** PRECOMPUTED results, labelled with their generation time and seeds:
  * size scaling;
  * Minimax vs Alpha-Beta by depth;
  * MCTS budgets;
  * scenario comparison.

  A separate table lists LIVE runs.

## 10. Measured results (precomputed; full tables in `docs/results_a3/results.md`)

Generated by `python -m app.experiments.benchmark` (625 s, pure Python, single thread). The configuration:

* root decision in scenario H;
* depths 2–5;
* 3 condition seeds;
* MCTS at depth 4 with 50/100/200/400 rollouts × 5 seeds;
* episodes for all 9 scenarios × 3 algorithms × 3 seeds on bench-3000 and on the full graph.

**Minimax vs Alpha-Beta.**

* Alpha-Beta returned the **same minimax value in every run** (all graphs, depths and seeds).
* Its pruning grows with depth. On the full graph:

  | depth | nodes visited (Minimax → Alpha-Beta) | reduction | runtime (Minimax → Alpha-Beta) |
  |---|---|---:|---|
  | 2 | 31 → 18 | 43 % | — |
  | 3 | 87 → 35 | 59 % | — |
  | 4 | 854 → 217 | 74 % | 3.9 s → 1.0 s |
  | 5 | 2,191 → 404 | 81 % | 7.2 s → 1.4 s |

* Across all graphs, depth-5 reductions range from 70 % to 85 %.

**Network size.**

* The tree size depends on the branching at the decision points, not directly on the graph size.
* What grows with the graph is the **cost per node**, because each node needs an A* cost-to-go search.
* Depth-4 Minimax runtime rises from 68 ms on bench-200 to 3.9 s on the full graph.

**MCTS budgets.** Decision quality is measured as the rate at which MCTS picks the action that is optimal under exact
minimax at the same depth.

| Graph | 50 rollouts | 100 | 200 | 400 |
|---|---:|---:|---:|---:|
| bench-1000 | 40 % | 67 % | 80 % | 100 % |
| bench-10000 | 40 % | 60 % | 80 % | 93 % |
| full | 100 % | 100 % | 100 % | 100 % |

* On the full graph the optimal action is clear-cut, so every budget finds it.
* The non-monotonic cases are reported as measured: bench-200 and bench-500, and bench-3000, which plateaus at 67 %.
* MCTS's estimated value is an *average* over rollouts, so it is less pessimistic than the minimax value. For
  example, on the full graph it is −32.1 versus −37.9 for minimax.

**Scenarios** (mean over 3 seeds, Alpha-Beta; actual cost increase over the no-disruption baseline):

| Scenario | full graph | bench-3000 |
|---|---:|---:|
| A normal | +27.6 % | +10.8 % |
| B heavy traffic | +29.9 % | +6.4 % |
| C waterlogging | +4.1 % | +3.4 % |
| D blockage | +38.9 % | +14.6 % |
| E false congestion | 0 % | +3.6 % |
| F false waterlogging | +0.1 % | +4.4 % |
| G false safety | +2.4 % | +6.9 % |
| H combined | +32.3 % | +11.5 % |
| I no disruption | 0 % | 0 % |

* **Misinformation produces a positive estimation gap.** Actual cost exceeds what the coordinator believed by 2.4–4.5
  cost units on bench-3000 (E/F/G). Physical disruptions leave the gap at 0, because they are reported truthfully.
* **On the full graph, lies rarely pay off for this source/destination pair.** The main-road route dominates its
  alternatives, so the truth-aware agent often finds no lie that makes the coordinator worse off and takes no action.
  This outcome is reported as measured, not tuned away.
* **Minimax and Alpha-Beta produce identical episodes,** as they must. MCTS episodes differ slightly.

## 11. Limitations

* **Simulated attributes.** All road attributes are simulated and are not calibrated to Dhaka data.
* **Coarse moves.** A MAX move is a segment choice followed by a fixed-length leg; this is how the game stays
  tractable on 49k vertices. Turn restrictions are ignored, as in Assignment 2.
* **Myopic disruptor.** The truth-aware disruptor looks one move ahead. Inside the coordinator's tree, MIN can only
  hurt the *estimated* utility, so lies are rarely chosen there. This is an inherent property of minimax under
  deception and is discussed above.
* **Small subsets.** On bench-200, a single closure can disconnect the destination, so values include the
  infeasibility penalty of −1000.
* **Pure Python.** Depth ≥ 6 on the full graph is slow, and a time limit is enforced. An incomplete search is recorded
  as incomplete; no value is invented.
