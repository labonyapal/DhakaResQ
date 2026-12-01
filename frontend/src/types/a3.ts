// Assignment 3 (adversarial routing) API types - kept separate from the Assignment 2 types.

export type A3Algorithm = "minimax" | "alphabeta" | "mcts";
export type LatLng = [number, number];

export interface CondDict {
  congestion: number;
  waterlogging: number;
  damage: number;
  safety: number;
  blocked: boolean;
}

export interface GraphInfo {
  name: string;
  kind: "full" | "benchmark";
  nodes: number;
  edges: number;
  arcs?: number;
  is_full_network: boolean;
  loaded?: boolean;
  raw_osm_nodes?: number;
  description?: string;
  source_latlon?: LatLng;
  target_latlon?: LatLng;
}

export interface ScenarioInfo {
  key: string;
  letter: string;
  title: string;
  profile: string;
  allowed_actions: string[];
  description: string;
  max_blocks: number;
}

export interface A3Meta {
  graphs: GraphInfo[];
  scenarios: ScenarioInfo[];
  algorithms: { key: A3Algorithm; label: string }[];
  policies: string[];
  actions: Record<string, { letter: string; label: string; layer: string }>;
  weights: Record<string, number | string>;
  game_defaults: Record<string, number | boolean>;
  attributes: Record<string, string>;
  data_notice: string;
}

export interface RoadEdge {
  id: number;
  coords: LatLng[];
  cls: string;
  name: string;
  len: number;
  oneway: number;
  c: number;
  w: number;
  d: number;
  s: number;
}

export interface RoadsPayload {
  graph: GraphInfo;
  scenario: string;
  seed: number;
  source: number;
  target: number;
  source_latlon: LatLng;
  target_latlon: LatLng;
  leg_m_default: number;
  edges: RoadEdge[];
  clipped_to_operating_area: boolean;
  edges_total: number;
}

export interface EdgeRecord {
  edge: number;
  name: string;
  class: string;
  length_m: number;
  actual: CondDict;
  reported: CondDict;
  misreported: string[];
  actual_cost: number | null;
  reported_cost: number | null;
  actual_breakdown: Record<string, number | boolean | null>;
}

export interface SearchStats {
  algorithm: A3Algorithm;
  depth_limit: number;
  nodes_visited: number;
  nodes_expanded: number;
  terminal_evals: number;
  max_depth: number;
  runtime_ms: number;
  children_generated: number;
  pruned_branches: number;
  cutoffs: number;
  pruning_pct: number | null;
  rollouts: number;
  rollout_steps: number;
  selections: number;
  expansions: number;
  backpropagations: number;
  uct_c: number | null;
  graph_searches: number;
}

export interface RootRow {
  action: string;
  kind: string;
  value?: number | null;
  bound?: string | null;
  visits?: number;
  mean_reward?: number | null;
  mean_utility?: number | null;
}

export interface MaxTurn {
  turn: number;
  player: "MAX";
  algorithm: A3Algorithm;
  action: string;
  kind: string;
  estimated_utility: number | null;
  planned_route_estimated_cost: number | null;
  planned_route_actual_cost: number | null;
  leg_actual_cost: number | null;
  leg_reported_cost: number | null;
  leg_km: number | null;
  misreported_segments_driven: number[];
  stats: SearchStats;
  search_completed: boolean;
  note: string;
  root: RootRow[];
  leg_coords: LatLng[];
  planned_route_coords: LatLng[];
  alternatives: { action: string; kind: string; estimated_cost: number | null; actual_cost: number | null; coords: LatLng[] }[];
  position_after_latlon: LatLng;
  overrides_after: EdgeRecord[];
}

export interface MinTurn {
  turn: number;
  player: "MIN";
  policy: string;
  action: string;
  kind: string;
  label: string;
  layer: string;
  edge: number | null;
  edges: number[];
  variant: "under" | "over" | null;
  before?: { actual: CondDict; reported: CondDict };
  after?: { actual: CondDict; reported: CondDict };
  misleading?: boolean;
  edge_name?: string;
  stretch_m?: number;
  edge_coords?: LatLng[][];
  policy_table?: { action: string; predicted_actual_cost_to_go: number }[];
  overrides_after: EdgeRecord[];
}

export type Turn = MaxTurn | MinTurn;

export interface RouteSummary {
  edges: number[];
  coords: LatLng[];
  km: number;
  actual_cost: number;
  estimated_cost: number;
  estimation_gap: number;
  actual_minutes: number;
  actual_utility: number;
  estimated_utility: number;
}

export interface EpisodeResult {
  run_id: number;
  result_source: "live";
  graph: GraphInfo;
  scenario: ScenarioInfo;
  algorithm: A3Algorithm;
  algorithm_label: string;
  search_config: Record<string, unknown>;
  game_config: Record<string, unknown>;
  weights: Record<string, unknown>;
  disruption_policy: string;
  seed: number;
  source_latlon: LatLng;
  target_latlon: LatLng;
  termination: string;
  reached_destination: boolean;
  turns: Turn[];
  final_route: RouteSummary;
  initial_plan: { coords: LatLng[]; estimated_cost: number; actual_cost_t0: number; km: number } | null;
  reroutes: number;
  disruptions: Record<string, number>;
  misreported_segments_driven: number[];
  totals: {
    decisions: number; nodes_visited: number; nodes_expanded: number; terminal_evals: number;
    pruned_branches: number; rollouts: number; runtime_ms: number; graph_searches: number;
    incomplete_searches: number;
  };
  wall_ms: number;
  baseline?: { termination: string; final_route: RouteSummary; reroutes: number };
  comparison?: {
    baseline_actual_cost: number; adversarial_actual_cost: number; cost_increase: number;
    cost_increase_pct: number; baseline_estimated_utility: number;
    adversarial_estimated_utility: number; estimated_utility_change: number;
  };
}

export interface GameParams {
  graph: string;
  scenario: string;
  seed: number;
  source?: { lat: number; lon: number } | null;
  target?: { lat: number; lon: number } | null;
  leg_m?: number | null;
  max_branch: number;
  disruption_budget: number;
}

export interface EpisodeParams extends GameParams {
  algorithm: A3Algorithm;
  depth: number;
  rollouts: number;
  policy: string;
}

export interface DecisionParams extends GameParams {
  depth: number;
  algorithms: A3Algorithm[];
  mcts_budgets: number[];
  mcts_seeds: number[];
}

export interface DecisionAlgResult {
  label: string;
  completed: boolean;
  note: string;
  action: string | null;
  kind: string | null;
  value: number | null;
  stats: SearchStats;
  root: RootRow[];
  route_coords: LatLng[] | null;
}

export interface MctsRun extends Omit<DecisionAlgResult, "label"> {
  budget: number;
  seed: number;
}

export interface MctsSummary {
  budget: number;
  runs: number;
  modal_action: string;
  stability: number;
  agrees_with_minimax: number | null;
  value_mean: number | null;
  value_sd: number | null;
  runtime_ms_mean: number;
  nodes_expanded_mean: number;
  nodes_visited_mean: number;
}

export interface DecisionResult {
  run_id: number;
  result_source: "live";
  graph: GraphInfo;
  scenario: ScenarioInfo;
  seed: number;
  depth: number;
  source_latlon: LatLng;
  target_latlon: LatLng;
  root_options: { action: string; kind: string; estimated_cost: number; coords: LatLng[] }[];
  results: Partial<Record<"minimax" | "alphabeta", DecisionAlgResult>>;
  checks?: { same_value: boolean; same_action: boolean; node_reduction_pct: number | null; expanded_reduction_pct: number };
  mcts: MctsRun[];
  mcts_summary: MctsSummary[];
}

export interface RunBriefA3 {
  id: number;
  created_at: string;
  kind: "episode" | "decision";
  source: "live";
  graph: string;
  scenario: string;
  algorithm: string;
  seed: number;
  runtime_ms: number;
  summary: Record<string, unknown>;
}

export interface BenchSearchAgg {
  graph: string; nodes: number; edges: number; depth: number; algorithm: "minimax" | "alphabeta";
  runs: number; completed: number; nodes_visited_mean: number | null; nodes_visited_sd: number | null;
  nodes_expanded_mean: number | null; terminal_evals_mean: number | null;
  pruned_branches_mean: number | null; pruning_pct_mean: number | null;
  node_reduction_pct_mean: number | null; runtime_ms_mean: number | null; runtime_ms_sd: number | null;
  value_mean: number | null; all_same_value: boolean | null;
}

export interface BenchMctsAgg {
  graph: string; nodes: number; edges: number; budget: number; runs: number;
  estimated_value_mean: number | null; estimated_value_sd: number | null; regret_mean: number | null;
  optimal_action_rate: number | null; decision_stability: number | null;
  nodes_expanded_mean: number | null; nodes_visited_mean: number | null;
  runtime_ms_mean: number | null; runtime_ms_sd: number | null;
}

export interface BenchScenarioAgg {
  graph: string; nodes: number; scenario: string; letter: string; algorithm: A3Algorithm; runs: number;
  reached_rate: number | null; actual_cost_mean: number | null; actual_cost_sd: number | null;
  baseline_actual_cost_mean: number | null; cost_increase_pct_mean: number | null;
  estimated_cost_mean: number | null; estimation_gap_mean: number | null; reroutes_mean: number | null;
  disruptions_mean: number | null; misreported_driven_mean: number | null;
  nodes_visited_mean: number | null; search_runtime_ms_mean: number | null;
}

export interface Benchmarks {
  result_source: "precomputed";
  generated_at: string;
  environment: { python: string; platform: string; note: string };
  config: Record<string, unknown> & { condition_seeds: number[]; mcts_seeds: number[]; episode_seeds: number[]; depths: number[]; mcts_budgets: number[] };
  graphs: (GraphInfo & { arcs: number })[];
  aggregates: { search: BenchSearchAgg[]; mcts: BenchMctsAgg[]; scenarios: BenchScenarioAgg[] };
  total_seconds: number;
  notice: string;
}
