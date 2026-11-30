# Experimental results (generated 2026-11-30T15:37:29+00:00)

Environment: Python 3.15.2 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 183 Stepping 1, GenuineIntel · 28 logical CPUs · database: postgresql

Limits (identical for all algorithms): 10.0 s time limit, 200,000 nodes (BT/CBJ), 20,000 iterations and 5 restarts (MC); solver seeds [1, 2, 3]. Values are mean ± population SD over the seeds.

## Scenarios and AC-3

| Scenario | Incidents | Units (avail.) | Variables | Routing | AC-3 arcs | Values removed | Mean domain before→after | AC-3 wipeouts | Unary wipeouts | AC-3 time |
|---|---|---|---|---|---|---|---|---|---|---|
| small-ample | 25 | 203 (191) | 65 | 4.0 s | 1,306 | 0 | 21.062 → 21.062 | 0 | 1 | 1.1 ms |
| small-scarce | 25 | 77 (65) | 58 | 6.1 s | 1,074 | 6 | 13.121 → 13.017 | 0 | 4 | 1.6 ms |
| medium-ample | 100 | 205 (196) | 196 | 11.8 s | 10,578 | 0 | 21.801 → 21.801 | 0 | 2 | 123.1 ms |
| medium-scarce | 100 | 80 (69) | 201 | 12.2 s | 15,202 | 217 | 14.756 → 13.677 | 0 | 2 | 22.3 ms |
| large-normal | 280 | 134 (119) | 574 | 12.3 s | 87,448 | 40 | 20.26 → 20.19 | 0 | 5 | 89.4 ms |
| large-scarce | 280 | 81 (64) | 598 | 12.0 s | 90,694 | 677 | 13.261 → 12.129 | 0 | 47 | 167.3 ms |

## small-ample (25 incidents, 65 slot variables, batch `6086bfac87a5`)

| Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|
| Solver time (ms) | 359.6 ± 59.3 | 999.1 ± 15.9 | 179.5 ± 8.2 |
| Nodes / iterations | 200027 | 200002 | 10003 ± 1 |
| Constraint checks | 84510 | 102295 | 8963 ± 205 |
| Backtracks | 11564 | 8348 | — |
| Backjumps | — | 0 | — |
| Restarts | — | — | 5.0 |
| Best conflict score | — | — | 0.0 |
| Feasibility rate | — | — | 1.00 |
| Incidents fully served | 24.0 | 24.0 | 24.0 |
| Fully served % | 96.0 | 96.0 | 96.0 |
| Super-emergency served | 7.0 | 7.0 | 7.0 |
| Emergency served | 14.0 | 14.0 | 14.0 |
| Slots filled % | 98.5 | 98.5 | 98.5 |
| Unmet slots | 1.0 | 1.0 | 1.0 |
| Unmet weight (objective) | 124 | 124 | 124 |
| Avg travel (min) | 18.27 | 18.18 | 12.78 ± 0.10 |
| Total route km | 405.5 | 402.4 | 241.5 ± 3.5 |
| Modelled cost | 1548 | 1546 | 1343 ± 12 |
| Utilisation % | 33.5 | 33.5 | 34.2 ± 0.2 |
| End-to-end time (ms) | 376 ± 59 | 1016 ± 16 | 196 ± 9 |

Validation: BT 3/3 validated, 0 violations · CBJ 3/3 validated, 0 violations · MC 3/3 validated, 0 violations.
Search completed (proved optimal) within limits: BT 0, CBJ 0 runs.

## small-scarce (25 incidents, 58 slot variables, batch `82c4423423e0`)

| Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|
| Solver time (ms) | 2844.6 ± 30.2 | 761.7 ± 27.2 | 489.3 ± 45.1 |
| Nodes / iterations | 200002 | 200006 | 10075 ± 37 |
| Constraint checks | 887721 | 396815 | 161558 ± 11181 |
| Backtracks | 85668 | 7991 | — |
| Backjumps | — | 0 | — |
| Restarts | — | — | 5.0 |
| Best conflict score | — | — | 0.0 |
| Feasibility rate | — | — | 1.00 |
| Incidents fully served | 18.0 | 18.0 | 18.3 ± 0.5 |
| Fully served % | 72.0 | 72.0 | 73.3 ± 1.9 |
| Super-emergency served | 2.0 | 2.0 | 2.0 |
| Emergency served | 13.0 | 13.0 | 12.0 |
| Slots filled % | 84.5 | 84.5 | 84.5 |
| Unmet slots | 9.0 | 9.0 | 9.0 |
| Unmet weight (objective) | 1137 | 1137 | 1206 ± 89 |
| Avg travel (min) | 25.82 | 26.33 | 23.77 ± 0.25 |
| Total route km | 403.7 | 414.0 | 369.1 ± 3.5 |
| Modelled cost | 1240 | 1266 | 1207 ± 5 |
| Utilisation % | 75.4 | 75.4 | 77.9 ± 0.7 |
| End-to-end time (ms) | 2850 ± 30 | 768 ± 27 | 495 ± 45 |

Validation: BT 3/3 validated, 0 violations · CBJ 3/3 validated, 0 violations · MC 3/3 validated, 0 violations.
Search completed (proved optimal) within limits: BT 0, CBJ 0 runs.

## medium-ample (100 incidents, 196 slot variables, batch `4edb3b61e0fb`)

| Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|
| Solver time (ms) | 572.0 ± 29.6 | 1275.5 ± 40.8 | 1026.3 ± 164.9 |
| Nodes / iterations | 200017 | 200017 | 10111 ± 70 |
| Constraint checks | 272477 | 343503 | 565331 ± 135454 |
| Backtracks | 13651 | 7961 | — |
| Backjumps | — | 0 | — |
| Restarts | — | — | 5.0 |
| Best conflict score | — | — | 0.0 |
| Feasibility rate | — | — | 1.00 |
| Incidents fully served | 99.0 | 99.0 | 88.3 ± 2.1 |
| Fully served % | 99.0 | 99.0 | 88.3 ± 2.1 |
| Super-emergency served | 14.0 | 14.0 | 13.7 ± 0.5 |
| Emergency served | 47.0 | 47.0 | 46.0 ± 0.8 |
| Slots filled % | 99.0 | 99.0 | 93.5 ± 1.0 |
| Unmet slots | 2.0 | 2.0 | 12.7 ± 2.1 |
| Unmet weight (objective) | 8112 | 8112 | 9512 ± 1940 |
| Avg travel (min) | 18.77 | 18.99 | 13.58 ± 0.27 |
| Total route km | 1200.5 | 1222.6 | 725.0 ± 24.0 |
| Modelled cost | 4404 | 4425 | 3684 ± 65 |
| Utilisation % | 80.1 | 80.6 | 79.1 ± 0.4 |
| End-to-end time (ms) | 625 ± 29 | 1329 ± 40 | 1081 ± 164 |

Validation: BT 3/3 validated, 0 violations · CBJ 3/3 validated, 0 violations · MC 3/3 validated, 0 violations.
Search completed (proved optimal) within limits: BT 0, CBJ 0 runs.

## medium-scarce (100 incidents, 201 slot variables, batch `42692d822686`)

| Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|
| Solver time (ms) | 2844.0 ± 43.2 | 1638.1 ± 25.5 | 2450.5 ± 248.3 |
| Nodes / iterations | 200000 | 200012 | 13398 ± 1449 |
| Constraint checks | 734869 | 491868 | 4219874 ± 549674 |
| Backtracks | 87786 | 9705 | — |
| Backjumps | — | 0 | — |
| Restarts | — | — | 5.0 |
| Best conflict score | — | — | 0.0 |
| Feasibility rate | — | — | 1.00 |
| Incidents fully served | 13.0 | 13.0 | 13.3 ± 0.9 |
| Fully served % | 13.0 | 13.0 | 13.3 ± 0.9 |
| Super-emergency served | 10.0 | 9.0 | 11.0 ± 0.8 |
| Emergency served | 3.0 | 4.0 | 2.3 ± 0.5 |
| Slots filled % | 41.3 | 42.3 | 43.3 ± 0.4 |
| Unmet slots | 118.0 | 116.0 | 114.0 ± 0.8 |
| Unmet weight (objective) | 40399 | 37424 | 36399 ± 1361 |
| Avg travel (min) | 25.49 | 24.39 | 21.35 ± 0.62 |
| Total route km | 660.5 | 649.7 | 541.5 ± 17.6 |
| Modelled cost | 2346 | 2360 | 2267 ± 31 |
| Utilisation % | 100.0 | 100.0 | 100.0 |
| End-to-end time (ms) | 2896 ± 42 | 1690 ± 28 | 2500 ± 247 |

Validation: BT 3/3 validated, 0 violations · CBJ 3/3 validated, 0 violations · MC 3/3 validated, 0 violations.
Search completed (proved optimal) within limits: BT 0, CBJ 0 runs.

## large-normal (280 incidents, 574 slot variables, batch `274343df2ab2`)

| Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|
| Solver time (ms) | 2737.8 ± 95.6 | 3052.9 ± 52.0 | 10000.4 ± 0.4 |
| Nodes / iterations | 200004 | 200009 | 13265 ± 1390 |
| Constraint checks | 589345 | 817648 | 18987952 ± 276119 |
| Backtracks | 50159 | 8414 | — |
| Backjumps | — | 0 | — |
| Restarts | — | — | 4.3 ± 0.5 |
| Best conflict score | — | — | 0.0 |
| Feasibility rate | — | — | 1.00 |
| Incidents fully served | 58.0 | 56.0 | 56.0 ± 0.8 |
| Fully served % | 20.7 | 20.0 | 20.0 ± 0.3 |
| Super-emergency served | 34.0 | 34.0 | 29.0 ± 1.6 |
| Emergency served | 24.0 | 21.0 | 26.3 ± 2.6 |
| Slots filled % | 43.2 | 41.5 | 43.5 ± 0.2 |
| Unmet slots | 326.0 | 336.0 | 324.3 ± 1.2 |
| Unmet weight (objective) | 802451 | 881580 | 967516 ± 49228 |
| Avg travel (min) | 19.57 | 20.21 | 15.73 ± 0.24 |
| Total route km | 1688.6 | 1681.7 | 1281.2 ± 26.0 |
| Modelled cost | 6191 | 6077 | 5775 ± 58 |
| Utilisation % | 100.0 | 100.0 | 100.0 |
| End-to-end time (ms) | 2988 ± 107 | 3292 ± 51 | 10239 ± 2 |

Validation: BT 3/3 validated, 0 violations · CBJ 3/3 validated, 0 violations · MC 3/3 validated, 0 violations.
Search completed (proved optimal) within limits: BT 0, CBJ 0 runs.

## large-scarce (280 incidents, 598 slot variables, batch `6fa7f5bc6ea1`)

| Metric | Backtracking | CBJ | Min-Conflicts |
|---|---|---|---|
| Solver time (ms) | 8631.2 ± 212.9 | 3394.7 ± 98.6 | 10046.0 ± 64.1 |
| Nodes / iterations | 200000 | 200022 | 11690 ± 1481 |
| Constraint checks | 1312260 | 1130719 | 22627915 ± 335924 |
| Backtracks | 114944 | 8952 | — |
| Backjumps | — | 190 | — |
| Restarts | — | — | 4.7 ± 0.5 |
| Best conflict score | — | — | 0.0 |
| Feasibility rate | — | — | 1.00 |
| Incidents fully served | 13.0 | 14.0 | 15.3 ± 1.2 |
| Fully served % | 4.6 | 5.0 | 5.5 ± 0.4 |
| Super-emergency served | 13.0 | 13.0 | 13.7 ± 0.5 |
| Emergency served | 0.0 | 1.0 | 1.7 ± 0.9 |
| Slots filled % | 19.9 | 21.4 | 22.4 ± 0.2 |
| Unmet slots | 479.0 | 470.0 | 464.3 ± 1.2 |
| Unmet weight (objective) | 2951313 | 2999204 | 2958202 ± 23007 |
| Avg travel (min) | 22.46 | 22.14 | 19.58 ± 0.43 |
| Total route km | 778.0 | 785.7 | 727.4 ± 26.9 |
| Modelled cost | 3081 | 3128 | 3186 ± 23 |
| Utilisation % | 100.0 | 100.0 | 100.0 |
| End-to-end time (ms) | 8860 ± 209 | 3621 ± 101 | 10270 ± 65 |

Validation: BT 3/3 validated, 0 violations · CBJ 3/3 validated, 0 violations · MC 3/3 validated, 0 violations.
Search completed (proved optimal) within limits: BT 0, CBJ 0 runs.
