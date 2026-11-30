# Technical Report: Dhaka Emergency Response Coordination & Resource Allocation System

*CSE 4111 Artificial Intelligence Lab: Constraint Satisfaction Problems*

> This report describes an academic simulation and decision-support prototype. All incidents, unit counts and road conditions are simulated. The road network is real OpenStreetMap data (© OpenStreetMap contributors, ODbL). Every number in §7 comes from actual runs (`docs/results/experiments.json`).

---

## 1. Problem

Many incidents happen at the same time across Dhaka: medical emergencies, fires, road accidents, flooding, open manholes and earthquakes. They compete for limited ambulances (based at hospitals), fire units (at fire stations) and rescue teams (at rescue bases). Each incident needs particular resource types, capabilities and quantities within a response window that depends on its priority. Road closures and waterlogging change which units can arrive in time. A unit cannot serve two incidents whose busy intervals overlap.

The system must:

* allocate feasibly wherever possible;
* favour critical incidents;
* never fabricate a dispatch;
* explain every unmet need.

## 2. Architecture

```
React/TS SPA (Vite, Tailwind, React-Leaflet, Recharts)
   │ REST (JSON), /api proxied in dev
FastAPI ── api/ (routers, Pydantic validation, OpenAPI)
   ├── services/   scenario · inventory · routing · allocation (orchestration, transactions)
   ├── routing/    OSM graph, spatial index, Dijkstra, road conditions, travel table
   ├── csp/        model · builder · ac3 · backtracking · cbj · min_conflicts · validator · analysis
   ├── simulation/ incident profiles, seeded generator, experiment runner
   └── models/ + database/   SQLAlchemy entities → PostgreSQL 16
```

**Routing and allocation are separate.** The routing module turns the OSM graph and the scenario's road conditions into a *travel table* `travel(base → incident)` and `back(incident → base)`. The CSP builder consumes only that table. The CSP code has no database or HTTP dependency, so it is unit-tested in isolation, and all three algorithms run on the *same* `CSPProblem` object.

**Road network.** The Overpass extract contains 159,843 OSM nodes and 30,157 drivable ways. It is contracted (without dropping geometry) to 49,721 routing vertices and 64,951 edges. Edge cost is `length / speed(class) × congestion × waterlogging`. Closed edges get cost ∞, so they are excluded. Locations are snapped to the largest strongly connected component (48,620 vertices) using a grid index.

The travel table uses one forward and one reverse Dijkstra per base. When there are fewer incidents than bases, it searches from the incident side instead; the result is exactly equivalent and this is checked by a test. Alternate routes use the penalty method: the best route's edges are inflated ×2.5 and the search is repeated, and the alternate is accepted only if at most 70 % of its length is shared. The dispatch view also shows the *free-flow* route and whether a simulated closure blocks it. See `docs/DATA.md` for provenance and all assumptions.

**Persistence.** The tables are `ResourceBase`, `Scenario`, `Resource`, `Incident`, `RoadCondition`, `ExperimentRun`, `Assignment` and `EventLog`. A run stores:

* its parameters, AC-3 statistics, solver statistics, metrics and timings;
* hardware/software settings;
* one `Assignment` row per slot, including unassigned slots and their reasons.

**Commit** applies a run inside one transaction. It locks the scenario's resource rows (`SELECT … FOR UPDATE`), rebuilds the problem from current data, re-validates every hard constraint, refuses units that are no longer available, and refuses a second commit.

## 3. Formal CSP model (X, D, C)

One representation is used everywhere: the builder, AC-3, all three solvers, the validator and the UI.

### 3.1 Variables X

There is one variable per resource slot: **X(i,k)** for incident *i* and required slot *k*. For example, a severity-3 fire expands to `FIRE1, FIRE2` (pump), `FIRE3` (ladder), `AMB1, AMB2` and `RESCUE1` (10 persons). The requirements come from the editable profiles in `data/seed_data/incident_profiles.json`.

Slots are *ranked* by priority class, then report time, then incident and slot index.

### 3.2 Domains D

A value is a tuple of unit codes:

* `(u)` is a single unit.
* `(u, v)` is a **joint deployment** of two rescue teams whose combined size meets a person requirement (for example 5 + 5 for a 10-person slot). This is only allowed when joint deployment is enabled.
* `()` is **UNASSIGNED (⊥)**: the slot is left unserved, at a penalty.

`D(i,k)` contains only units that pass every **unary** constraint:

* type;
* capability ⊆ unit tags;
* ambulance capacity / team size (or pair sum);
* state = `available`;
* a route exists under current closures;
* turnout + travel ≤ the priority's response window.

Every elimination is counted by reason, so unserved slots can be explained. Values are sorted by arrival time and capped at 24 per slot (configurable; the same for all algorithms). ⊥ is appended for partial allocation.

### 3.3 Constraints C

| Constraint | Kind | How it is enforced |
|---|---|---|
| Type compatibility | unary | domain construction; validator |
| Capability compatibility | unary | domain construction; validator |
| Availability | unary | only `available` units enter domains; validator |
| Capacity / team size | unary | ambulance capacity ≥ demand; single team ≥ persons, or a joint pair summing ≥ persons |
| Road accessibility | unary | a unit with no route under the scenario's closures is excluded |
| Travel-time deadline | unary | turnout + shortest travel ≤ window (30/60/120 min, configurable) |
| **No overlapping assignment** | binary | `C(Xa, Xb)`: violated if the two values share a unit *r* whose busy intervals overlap. Busy interval = `[t_i, t_i + turnout + travel + service + return]`. Two slots of the same incident always overlap, which forces distinct units. |
| **Priority precedence** | binary | a slot of a strictly lower priority class may not hold a unit *r* that a higher-class slot *could* use (*r* ∈ D₀ of that slot, overlapping interval) while that higher-class slot is ⊥ |
| Budget / cost | global | Σ cost ≤ B, if the scenario sets a budget; checked during search and by the validator. Cost never relaxes any safety constraint. |
| Demand satisfaction | definition | an incident counts as *fully served* only if all its slots are filled; otherwise it is *partial* or *unserved* |

**Hard constraints vs. soft objective.** All rows above are hard constraints. ⊥ is legal but penalised, which makes this a **weighted partial CSP (Max-CSP)**. The objective is lexicographic:

1. minimise unmet weight Σ w(⊥ slots), where `w_less = 1`, `w_emerg = n_less + 1` and `w_super = n_emerg·w_emerg + n_less + 1`. With these weights one unmet super-emergency slot outweighs *all* lower-priority slots combined, so the ordering is exact, not approximate;
2. then minimise total travel time.

**Why the precedence constraint exists.** Without it, ⊥ is compatible with every value, so AC-3 could never prune anything in a partial CSP. The precedence constraint encodes the policy "a scarce unit goes to a critical incident first". It makes ⊥ a non-universal support, so arc consistency becomes meaningful. AC-3 can then prove, for example, that a less-urgent slot can never use the only ambulance a super-emergency needs.

It applies only *across* priority classes. Inside one class, ordering by report time is arbitrary, and an earlier design that applied it to every rank pair caused heavy thrashing in Backtracking (see §8).

## 4. AC-3

Implemented in `csp/ac3.py` as Mackworth's AC-3:

* The queue starts with every directed arc (Xi, Xj) for constrained pairs. Xi and Xj are neighbours when they can use a common unit in overlapping intervals; this is computed with a sweep over each unit's intervals.
* `revise(Xi, Xj)` removes each value of Xi that has no supporting value in Xj.
* When D(Xi) shrinks, every arc (Xk, Xi) with k ≠ j is re-enqueued.

A sound shortcut skips `revise`. Values hold at most two units, so if D(Xj) contains three pairwise unit-disjoint values, every value of Xi has a support. This keeps AC-3 at 1–170 ms on 600-variable problems with about 90 k arcs.

Three outcomes are reported:

* **Total wipeout:** a domain becomes empty (only possible in strict mode, without ⊥). The CSP is inconsistent, and the failing slot and arc are reported.
* **Real-domain wipeout:** every resource value of a slot is pruned and only ⊥ remains. That slot provably cannot be served alongside higher-priority demand.
* **Unary wipeout:** no unit passes the unary constraints. The per-reason elimination counts are shown.

The log records domain sizes before and after, revisions, values removed, constraint checks, time, and the first 400 removals as `revise(slot, arc): removed value — constraint`.

**What AC-3 does not do.** It enforces pairwise consistency only. The no-overlap constraint is decomposed into binary constraints, which is weaker than a global all-different or cumulative propagator: AC-3 cannot see pigeonhole conflicts such as three slots and two units. The test `test_strict_mode_infeasible_detected_by_search` shows search detecting exactly this case. The budget constraint is global and is checked during search and by the validator.

AC-3 preserves solutions: it never removes a value that belongs to some consistent assignment. The test `test_ac3_preserves_optimum` confirms that searching on the AC-3-reduced domains gives the same optimum as searching on the raw domains.

## 5. Solving strategies

All three algorithms receive the same AC-3-reduced domains, the same constraint functions and the same objective. BT and CBJ share the same node limit; all three share the same time limit.

### 5.1 Backtracking (`csp/backtracking.py`)

Exact variant: **chronological backtracking + forward checking + branch-and-bound**.

* **Variable ordering:**
  1. priority tier;
  2. dynamic **MRV** (fewest remaining *resource* values in the forward-checked domain);
  3. **degree** (most constraint neighbours);
  4. rank.
* **Value ordering:** **LCV**. A value whose units are wanted by the fewest other slots comes first, with ties broken by travel time. ⊥ is always last.
* **Forward checking:** after `X = v`, it prunes values of unassigned neighbours that conflict with `v`. These are found through a unit → slot index, so only affected slots are touched. If any domain is emptied, the value is rejected.
* **Branch-and-bound:** the lower bound is the unmet weight so far plus the weight of every unassigned slot whose domain has no resource value left. The travel so far is a lower bound on travel. A subtree is pruned if it cannot beat the incumbent on (unmet, travel).
* **Statistics:** nodes (assignments tried), constraint checks, backtracks (dead ends), FC wipeouts, bound prunes, number of improving solutions, time to first solution, and proved-optimal (search exhausted before the limits).

### 5.2 Conflict-Directed Backjumping (`csp/cbj.py`)

Exact variant: **Prosser's CBJ with backward checking + branch-and-bound**, using a static order with the same keys as BT and LCV value ordering.

**Conflict-set construction.** For depth *d*, `conf(d)` gathers the reasons each value of X_d was rejected:

| Rejection cause | Added to conf(d) |
|---|---|
| binary conflict with past assignments | the **earliest** conflicting depth. Candidates come from the unit index and are checked in depth order. |
| ⊥ would exceed the incumbent's unmet weight | every depth currently assigned ⊥ (only they contribute to unmet weight) |
| unmet tied with the incumbent and travel bound reached | every past depth (travel depends on all of them) |
| budget exceeded | every depth holding a resource value |

**Backjump and merge.** At a dead end at depth *d*, the search jumps to `h = max(conf(d))` and sets `conf(h) ← conf(h) ∪ conf(d) − {h}`. Every depth in (h, d] is unassigned and its conflict set cleared. If `conf(d) = ∅`, no past choice can help, so the search space is exhausted and the incumbent is optimal.

**After a solution.** The bound tightens and the leaf is rejected with conf ⊇ all past depths. Nogoods learned under a looser bound stay valid under a tighter one, so CBJ remains sound.

**It really jumps.** `test_cbj_backjumps_over_irrelevant_variables` builds X0 ∈ {a, b} (a tried first), three irrelevant variables X1..X3, and X4, whose values all contain unit *a*. CBJ jumps straight from depth 4 to depth 0 (`max_jump_distance = 4`, 3 variables skipped) and finds X0 = b.

Statistics: nodes, checks, backtracks, backjumps (jumps that skip at least one variable), variables skipped, maximum jump distance.

### 5.3 Min-Conflicts local search (`csp/min_conflicts.py`)

* **Initial state:** a complete assignment. Slots are visited by priority with random tie order, and each takes its least-conflicting value.
* **Repair step:** pick a conflicted slot uniformly at random. Give it the value that minimises, in order: number of hard violations, unmet penalty, travel. Remaining ties are broken randomly.
* **Improvement step:** when there are zero hard violations, record the state if it beats the incumbent. Then force one ⊥ slot of the highest unmet priority class onto its least-conflicting resource value. The resulting conflicts are repaired by later steps, which gives a min-conflicts optimisation walk.
* **Restarts:** after `patience` steps without improvement, up to `max_restarts` times, within a global iteration budget. The seed is fixed and recorded, and `test_min_conflicts_reproducible_with_seed_and_zero_violations` checks reproducibility.
* **Handling unassigned slots and violations:** ⊥ is a value, not a violation. Only states with zero hard violations can become the result. If none were ever reached, a documented *projection repair* sets the lowest-priority conflicting holders to ⊥ until the state is feasible, and the number of repaired slots is reported. This was never needed in the experiments: the feasibility rate was 1.00 everywhere.
* **Statistics:** iterations, restarts, best conflict score, feasibility rate (fraction of restarts that reached a feasible state), time.

### 5.4 Independent validation

`csp/validator.py` re-checks *every* hard constraint from raw data: units, incidents and the routing table. It does not reuse solver domains or cached intervals. A run is marked feasible, and can be committed, only if the validator returns no violations.

## 6. Experimental design

* **Scenarios.** Six scenarios with fixed generation seeds, at three scales and supply levels ranging from feasible to deliberately over-subscribed:

  | Scenario | Incidents | Supply | Road conditions |
  |---|---|---|---|
  | small-ample | 25 | ample | light |
  | small-scarce | 25 | scarce | heavy |
  | medium-ample | 100 | ample | light |
  | medium-scarce | 100 | scarce | heavy |
  | large-normal | 280 | normal | light |
  | large-scarce | 280 | scarce | heavy |

  Arrival spans are 45, 120 and 240 simulated minutes for small, medium and large.
* **Fairness.** For each scenario, the routing table, the CSP and the AC-3 run are computed once. All three algorithms then run on those identical domains for solver seeds 1, 2 and 3.
* **Limits.** 10 s time limit; 200,000 nodes for BT and CBJ; 20,000 iterations and 5 restarts for MC.
* **Statistics.** Mean ± population SD. BT and CBJ are deterministic, so their spread reflects timing noise only.
* **Environment.** Python 3.15.2, Windows 11, Intel 64 Family 6 Model 183 (28 logical CPUs), PostgreSQL 16.
* **Timing.** AC-3 time, solver time and end-to-end time are reported separately. Routing time (4–12 s per new scenario) is cached and shared by all runs on that scenario.

Reproduce with `python -m app.simulation.experiments`. The full tables are in `docs/results/results.md`.

## 7. Results

### 7.1 AC-3

| Scenario | Vars | Arcs | Values removed | Mean domain (before → after) | Real-domain wipeouts | Unary wipeouts | Time |
|---|---|---|---|---|---|---|---|
| small-ample | 65 | 1,306 | 0 | 21.06 → 21.06 | 0 | 1 | 1.1 ms |
| small-scarce | 58 | 1,074 | 6 | 13.12 → 13.02 | 0 | 4 | 1.6 ms |
| medium-ample | 196 | 10,578 | 0 | 21.80 → 21.80 | 0 | 2 | 123 ms |
| medium-scarce | 201 | 15,202 | 217 | 14.76 → 13.68 | 0 | 2 | 22 ms |
| large-normal | 574 | 87,448 | 40 | 20.26 → 20.19 | 0 | 5 | 89 ms |
| large-scarce | 598 | 90,694 | 677 | 13.26 → 12.13 | 0 | 47 | 167 ms |

AC-3 prunes substantially only when supply is scarce: 677 values in large-scarce versus 0 when supply is ample. This is expected. Precedence pruning needs a higher-class slot whose domain is small enough that it *depends* on a particular unit. With ample supply, almost every domain contains three or more disjoint options, so every value is supported.

Unary wipeouts, meaning slots no unit can reach in time, grow with scarcity: 47 slots in large-scarce. These are mostly specialist needs (confined-space or collapse-search teams, ladder units) combined with the 30-minute window and closures.

### 7.2 Solver comparison (mean over 3 seeds; ± SD where non-zero)

| Scenario | Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|---|
| small-ample | solver time | 360 ms | 999 ms | **180 ms** |
| | fully served / unmet slots | 24/25 · 1 | 24/25 · 1 | 24/25 · 1 |
| | avg travel | 18.3 min | 18.2 min | **12.8 min** |
| small-scarce | solver time | 2845 ms | 762 ms | **489 ms** |
| | unmet weight (objective) | **1137** | **1137** | 1206 ± 89 |
| | backtracks | 85,668 | 7,991 | — |
| medium-ample | fully served / unmet slots | **99/100 · 2** | **99/100 · 2** | 88.3/100 · 12.7 |
| | unmet weight | **8112** | **8112** | 9512 ± 1940 |
| | avg travel | 18.8 min | 19.0 min | **13.6 min** |
| medium-scarce | unmet weight | 40,399 | 37,424 | **36,399 ± 1361** |
| | super-emergency incidents served | 10 | 9 | **11.0 ± 0.8** |
| | solver time | 2844 ms | **1638 ms** | 2451 ms |
| large-normal | unmet weight | **802,451** | 881,580 | 967,516 ± 49,228 |
| | super-emergency incidents served | **34** | **34** | 29.0 ± 1.6 |
| | solver time | **2738 ms** | 3053 ms | 10,000 ms (limit) |
| large-scarce | unmet weight | **2,951,313** | 2,999,204 | 2,958,202 ± 23,007 |
| | slots filled | 19.9 % | 21.4 % | **22.4 %** |
| | solver time / backtracks | 8631 ms / 114,944 | **3395 ms** / 8,952 (190 backjumps) | 10,046 ms |

**Validation: all 54 runs had 0 hard-constraint violations.**

Charts: ![solver time](results/chart_solver_ms.svg) ![incidents served](results/chart_incidents_fully_served_pct.svg) ![unmet slots](results/chart_slots_unmet.svg) ![search effort](results/chart_nodes.svg) ![travel](results/chart_avg_travel_minutes.svg)

### 7.3 Discussion

**Allocation quality versus speed.**

* **Feasible scenarios (ample supply).** The systematic searches are clearly better on the primary objective. In medium-ample, BT and CBJ serve 99/100 incidents with 2 unmet slots; MC serves about 88 with about 13 unmet. Their LCV-guided first descent already meets nearly all demand.
* **Travel time.** MC consistently finds allocations with **25–40 % shorter travel** (12.8 vs 18.3 min in small-ample). This follows from the value-ordering trade-off. LCV deliberately prefers units few others want, which protects feasibility under contention but gives up proximity. MC's value choice minimises travel once conflicts are zero. Branch-and-bound cannot close that gap within 200 k nodes on 60–600 variables, which is why no run proved optimality (see below).
* **Over-subscribed scenarios.** The three methods converge, because the hard core is then "who gets the few reachable units". In medium-scarce MC had the best objective and the most super-emergencies served. In large-scarce BT had the best objective, while CBJ and MC filled more slots. When unmet weights are close, lexicographic weighting can rank an allocation with fewer filled slots higher, because it serves one more high-priority slot.

**Speed and scalability.**

* BT's time grows fastest with scarcity: 360 ms → 2.8 s on small instances, and 8.6 s on large-scarce. Each BT node pays for forward checking, and scarce domains cause many FC dead ends: 85–115 k backtracks.
* CBJ, which uses backward checking, makes **10× fewer backtracks** in scarce scenarios (about 8–9 k), because it rejects values cheaply against past assignments only. It was the fastest systematic method under scarcity: 762 ms versus 2845 ms on small-scarce, and 3.4 s versus 8.6 s on large-scarce. It is slower on ample instances, where FC rarely prunes and CBJ's per-node conflict bookkeeping dominates.
* MC's cost per iteration grows with neighbourhood size: 18–22 M constraint checks on large instances. It hit the 10 s limit on both large scenarios.
* AC-3 adds at most 167 ms everywhere, which is negligible compared with search. Routing (4–12 s, cached per scenario) is the largest fixed cost.

**Completeness.** BT and CBJ are complete, but the weighted objective makes the search space enormous. Every run stopped at the 200 k-node limit with an *anytime* incumbent, and none proved optimality. Only the small hand-built test instances were searched exhaustively. There BT and CBJ always agree on the optimum, and MC never beats it.

**How often CBJ actually backjumps.** Backjumps were rare: 0 in five scenarios and 190 in large-scarce. This is a property of the model, not an implementation defect (the constructed test shows long jumps). Two things cause it:

1. ⊥ is in every domain, and tier-first ordering means the precedence constraint never fails because of an earlier, lower-class choice. Most dead ends therefore come from the bound.
2. Bound failures on travel name every past variable as a culprit, which makes the jump chronological.

Real jumps appear only when scarcity creates genuine binary dead ends, as in large-scarce. In a strict CSP (no ⊥), CBJ's advantage would be far larger.

**Effect of scarcity.** As supply falls from ample to scarce, fully served incidents collapse: 99 % → 13 % at medium scale. Utilisation reaches 100 %, AC-3 pruning and unary wipeouts rise sharply, and super-emergency incidents keep their share because of the lexicographic weights and the precedence constraint. Every unmet slot carries an explanation: no eligible unit and why (deadline, closure, capability, capacity); pruned by AC-3; or all candidates committed to overlapping higher-priority work (the blocking slot is named).

## 8. Limitations and honest notes

* **Simulated data.** Unit counts, capabilities, states, incidents, closures, waterlogging and congestion are synthetic. Response windows (30/60/120) and speeds are assignment parameters, not official values. OSM supplies geometry only: there is no live traffic, flood status or incident feed.
* **Time model.** A unit returns to its base after each job, with no chaining between incidents. Dispatch happens at the report time, and travel times are static within a scenario.
* **Bounded domains.** Domains are capped at 24 values, nearest first, identically for every algorithm, so all comparisons stay fair. The cap was hit often:

  | Scenario | Slots whose domain was truncated |
  |---|---|
  | small-ample | 42/65 |
  | small-scarce | 13/58 |
  | medium-ample | 164/196 |
  | medium-scarce | 58/201 |
  | large-normal | 355/574 |
  | large-scarce | 155/598 |

  Results are therefore optimal, at best, only with respect to the capped domains. Dropped values are always the farthest units, which also favours short travel. The cap (`max_domain` in `simulation_config.json`) is a scalability trade-off: raising it enlarges AC-3's arc set and the search space.
* **Precedence scope.** The precedence constraint applies only across priority classes. An earlier version applied it to every rank pair. With MRV choosing low-rank slots first, it stripped ⊥ from unassigned higher-rank slots, and chronological BT thrashed (no solution within 200 k nodes on 100 incidents). The fix was to order by tier first and apply precedence only across classes. This is documented here because it shapes the BT/CBJ behaviour reported above.
* **Optimality.** Branch-and-bound never proved optimality at these sizes. The results are best-found within equal limits.
* **Environment.** Pure-Python Dijkstra is used because SciPy's compiled extensions were blocked by Windows Application Control on the development machine. Graph processing stays server-side; the browser receives only markers, the major-road layer and route polylines.
* **OSM data.** Turn restrictions and `maxspeed` are ignored, and the bounding box clips the urban periphery.

## 9. Conclusion

The system turns real Dhaka road data and simulated demand into a weighted partial CSP. AC-3 provides provable pruning and wipeout diagnostics at negligible cost, and every reported allocation is independently validated: 54 of 54 experiment runs had zero hard violations, and unserved demand is always visible and explained.

* **Backtracking** with FC/MRV/LCV gives the best primary objective when supply is adequate, but becomes expensive as scarcity grows.
* **CBJ** is the most efficient systematic search under scarcity, with an order of magnitude fewer backtracks, although in this partial-CSP formulation it rarely needs long jumps.
* **Min-Conflicts** is fast on small instances, finds markedly shorter routes, and is competitive when demand far exceeds supply. However, it can leave avoidable unmet demand in feasible scenarios and scales worst per iteration.

A practical deployment of this design would use a systematic search for the priority-feasibility core and local search to polish travel time.
