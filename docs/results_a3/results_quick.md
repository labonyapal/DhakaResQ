# Assignment 3 – precomputed benchmark results

Generated 2026-11-30T21:21:05+00:00 by `python -m app.experiments.benchmark` (Python 3.15.2, Windows-11-10.0.26300-SP0). All values are measured from real executions; raw rows are in `data/benchmarks/results/a3_benchmarks.json`. Road attributes are SIMULATED.

## Graphs

| graph | vertices | road segments | directed arcs | kind |
|---|---:|---:|---:|---|
| bench-200 | 201 | 268 | 419 | subset (benchmark) |
| bench-1000 | 1,016 | 1,335 | 2,183 | subset (benchmark) |

## Minimax vs Alpha-Beta (scenario `combined`, root decision, mean over condition seeds [1, 2])

| graph | depth | algorithm | completed | nodes visited | expanded | leaf evals | pruned branches | pruning % | node reduction % | runtime ms | value |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bench-200 | 2 | alphabeta | 2/2 | 20.0 | 3.0 | 17.0 | 13.0 | 40.6 | 39.4 | 4.0 | -510.557 |
| bench-200 | 2 | minimax | 2/2 | 33.0 | 3.0 | 30.0 | 0.0 | — | — | 5.5 | -510.557 |
| bench-200 | 3 | alphabeta | 2/2 | 36.0 | 18.5 | 17.5 | 28.0 | 44.5 | 60.0 | 5.8 | -510.557 |
| bench-200 | 3 | minimax | 2/2 | 90.0 | 31.5 | 58.5 | 0.0 | — | — | 9.2 | -510.557 |
| bench-200 | 4 | alphabeta | 2/2 | 300.5 | 37.5 | 263.0 | 47.0 | 14.2 | 67.9 | 45.3 | -517.909 |
| bench-200 | 4 | minimax | 2/2 | 936.0 | 88.5 | 847.5 | 0.0 | — | — | 84.6 | -517.909 |
| bench-1000 | 2 | alphabeta | 2/2 | 28.0 | 4.0 | 24.0 | 21.0 | 43.8 | 42.9 | 24.9 | -44.680 |
| bench-1000 | 2 | minimax | 2/2 | 49.0 | 4.0 | 45.0 | 0.0 | — | — | 30.1 | -44.680 |
| bench-1000 | 3 | alphabeta | 2/2 | 55.0 | 28.0 | 27.0 | 42.0 | 44.7 | 60.4 | 44.2 | -44.680 |
| bench-1000 | 3 | minimax | 2/2 | 139.0 | 49.0 | 90.0 | 0.0 | — | — | 68.9 | -44.680 |
| bench-1000 | 4 | alphabeta | 2/2 | 463.5 | 61.0 | 402.5 | 119.0 | 23.0 | 70.4 | 350.3 | -45.848 |
| bench-1000 | 4 | minimax | 2/2 | 1,547.0 | 139.0 | 1,408.0 | 0.0 | — | — | 709.9 | -45.848 |

## MCTS rollout budgets (depth 4, 2 condition seeds × 2 MCTS seeds)

| graph | rollouts | est. value (mean ± sd) | regret vs minimax | optimal-action rate | stability | nodes expanded | runtime ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| bench-200 | 50 | -216.753 ± 228.258 | 0.098 | 0.75 | 0.75 | 42.8 | 27.1 |
| bench-200 | 100 | -234.975 ± 249.106 | 0.098 | 0.75 | 0.75 | 82.5 | 42.9 |
| bench-200 | 200 | -358.155 ± 391.146 | 0.098 | 0.75 | 0.75 | 134.5 | 52.3 |
| bench-1000 | 50 | -43.032 ± 7.159 | 5.475 | 0.50 | 0.75 | 51.0 | 147.1 |
| bench-1000 | 100 | -43.299 ± 7.124 | 5.418 | 0.50 | 1.00 | 101.0 | 233.0 |
| bench-1000 | 200 | -43.548 ± 7.171 | 5.475 | 0.50 | 0.75 | 201.0 | 327.6 |

## Scenario episodes (policy `greedy`, depth 4, MCTS 100 rollouts, seeds [1])

| graph | scenario | algorithm | reached | actual cost | baseline cost | Δ % | estimated cost | gap (actual − est.) | reroutes | disruptions | nodes visited | search ms |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| bench-1000 | A normal | alphabeta | 1.00 | 22.57 | 18.66 | 20.9 | 22.57 | 0.00 | 2.0 | 4.0 | 239 | 108 |
| bench-1000 | A normal | mcts | 1.00 | 20.11 | 18.66 | 7.8 | 20.11 | 0.00 | 2.0 | 4.0 | 3,898 | 167 |
| bench-1000 | A normal | minimax | 1.00 | 22.57 | 18.66 | 20.9 | 22.57 | 0.00 | 2.0 | 4.0 | 467 | 190 |
| bench-1000 | B heavy_traffic | alphabeta | 1.00 | 24.69 | 22.90 | 7.8 | 24.69 | 0.00 | 2.0 | 4.0 | 144 | 41 |
| bench-1000 | B heavy_traffic | mcts | 1.00 | 24.69 | 22.90 | 7.8 | 24.69 | 0.00 | 2.0 | 4.0 | 3,937 | 69 |
| bench-1000 | B heavy_traffic | minimax | 1.00 | 24.69 | 22.90 | 7.8 | 24.69 | 0.00 | 2.0 | 4.0 | 257 | 60 |
| bench-1000 | C waterlogging | alphabeta | 1.00 | 39.48 | 38.99 | 1.3 | 39.48 | 0.00 | 0.0 | 3.0 | 239 | 54 |
| bench-1000 | C waterlogging | mcts | 1.00 | 40.97 | 38.99 | 5.1 | 40.97 | 0.00 | 0.0 | 3.0 | 4,343 | 152 |
| bench-1000 | C waterlogging | minimax | 1.00 | 39.48 | 38.99 | 1.3 | 39.48 | 0.00 | 0.0 | 3.0 | 562 | 83 |
| bench-1000 | D blockage | alphabeta | 1.00 | 22.47 | 18.66 | 20.4 | 22.47 | 0.00 | 2.0 | 3.0 | 182 | 77 |
| bench-1000 | D blockage | mcts | 1.00 | 20.27 | 18.66 | 8.6 | 20.27 | 0.00 | 3.0 | 3.0 | 3,952 | 99 |
| bench-1000 | D blockage | minimax | 1.00 | 22.47 | 18.66 | 20.4 | 22.47 | 0.00 | 2.0 | 3.0 | 255 | 104 |
| bench-1000 | E false_congestion | alphabeta | 1.00 | 25.47 | 22.90 | 11.2 | 22.62 | 2.85 | 2.0 | 2.0 | 266 | 89 |
| bench-1000 | E false_congestion | mcts | 1.00 | 27.64 | 22.90 | 20.7 | 22.42 | 5.22 | 1.0 | 2.0 | 3,898 | 174 |
| bench-1000 | E false_congestion | minimax | 1.00 | 25.47 | 22.90 | 11.2 | 22.62 | 2.85 | 2.0 | 2.0 | 505 | 133 |
| bench-1000 | F false_waterlogging | alphabeta | 1.00 | 43.71 | 38.99 | 12.1 | 36.69 | 7.03 | 3.0 | 3.0 | 223 | 91 |
| bench-1000 | F false_waterlogging | mcts | 1.00 | 41.66 | 38.99 | 6.8 | 38.54 | 3.11 | 2.0 | 2.0 | 4,391 | 203 |
| bench-1000 | F false_waterlogging | minimax | 1.00 | 43.71 | 38.99 | 12.1 | 36.69 | 7.03 | 3.0 | 3.0 | 474 | 145 |
| bench-1000 | G false_safety | alphabeta | 1.00 | 30.51 | 26.78 | 13.9 | 21.38 | 9.12 | 4.0 | 4.0 | 246 | 88 |
| bench-1000 | G false_safety | mcts | 1.00 | 31.16 | 26.78 | 16.4 | 22.03 | 9.12 | 3.0 | 4.0 | 3,905 | 221 |
| bench-1000 | G false_safety | minimax | 1.00 | 30.51 | 26.78 | 13.9 | 21.38 | 9.12 | 4.0 | 4.0 | 394 | 116 |
| bench-1000 | H combined | alphabeta | 1.00 | 48.68 | 34.94 | 39.3 | 40.89 | 7.79 | 3.0 | 4.0 | 1,918 | 1,120 |
| bench-1000 | H combined | mcts | 1.00 | 50.63 | 34.94 | 44.9 | 44.52 | 6.11 | 3.0 | 4.0 | 5,148 | 626 |
| bench-1000 | H combined | minimax | 1.00 | 48.68 | 34.94 | 39.3 | 40.89 | 7.79 | 3.0 | 4.0 | 3,336 | 1,508 |
| bench-1000 | I no_disruption | alphabeta | 1.00 | 18.66 | 18.66 | 0.0 | 18.66 | 0.00 | 0.0 | 0.0 | 97 | 18 |
| bench-1000 | I no_disruption | mcts | 1.00 | 18.66 | 18.66 | 0.0 | 18.66 | 0.00 | 0.0 | 0.0 | 4,001 | 25 |
| bench-1000 | I no_disruption | minimax | 1.00 | 18.66 | 18.66 | 0.0 | 18.66 | 0.00 | 0.0 | 0.0 | 97 | 19 |
