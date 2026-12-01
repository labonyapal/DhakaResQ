// Types mirroring the FastAPI responses (backend/app/schemas/api.py and services).

export type Priority = "super_emergency" | "emergency" | "less_urgent";
export type Category = "medical" | "fire" | "road_accident" | "flood" | "manhole" | "earthquake";
export type RType = "ambulance" | "fire" | "rescue";
export type Algorithm = "backtracking" | "cbj" | "min_conflicts";
export type IncidentStatus = "open" | "allocated" | "partial" | "unallocated" | "closed";
export type ResourceState =
  | "available" | "assigned" | "en_route" | "on_scene" | "returning" | "unavailable";

export interface Requirement {
  type: RType;
  count: number;
  capabilities?: string[];
  persons?: number;
  min_capacity?: number;
  allow_joint?: boolean;
}

export interface Incident {
  id: number;
  scenario_id: number;
  code: string;
  category: Category;
  severity: number;
  priority: Priority;
  lat: number;
  lon: number;
  node_id: number;
  location_label: string;
  reported_minute: number;
  created_at: string;
  status: IncidentStatus;
  requirements: Requirement[];
  service_minutes: number;
  notes: string;
}

export interface Resource {
  id: number;
  scenario_id: number;
  code: string;
  rtype: RType;
  base_id: string;
  capabilities: string[];
  capacity: number;
  team_size: number;
  state: ResourceState;
  initial_state: string;
  cost_base: number;
  cost_per_km: number;
  /** incidents this unit is committed to (committed runs only); empty while available */
  assigned_incidents: string[];
}

export interface Base {
  id: string;
  kind: "hospital" | "fire_station" | "rescue_base";
  name: string;
  lat: number;
  lon: number;
  node_id: number;
  source: "OSM" | "SIMULATED";
  osm_ref: string | null;
}

export interface ScenarioBrief {
  id: number;
  name: string;
  scale: string;
  seed: number;
  config: Record<string, unknown> & { response_windows_minutes?: Record<Priority, number> };
  created_at: string;
  incident_count: number;
  resource_count: number;
}

export interface PriorityMetrics {
  incidents: number;
  fully_served_within_window: number;
  slots: number;
  slots_filled: number;
}

export interface RunMetrics {
  solution_found: boolean;
  incidents_total: number;
  incidents_fully_served: number;
  incidents_partial: number;
  incidents_unserved: number;
  incidents_fully_served_pct: number;
  slots_total: number;
  slots_filled: number;
  slots_unmet: number;
  slots_filled_pct: number;
  priority: Record<Priority, PriorityMetrics>;
  unmet_weight: number;
  total_travel_minutes: number;
  avg_travel_minutes: number;
  total_route_km: number;
  avg_route_km: number;
  total_cost: number;
  units_used: number;
  units_available: number;
  utilization_pct: number;
  unmet_reason_counts: Record<string, number>;
}

export interface AC3Summary {
  consistent: boolean;
  variables: number;
  arcs_initial: number;
  arcs_processed: number;
  revisions: number;
  values_removed: number;
  constraint_checks: number;
  time_ms: number;
  domain_total_before: number;
  domain_total_after: number;
  domain_mean_before: number;
  domain_mean_after: number;
  unary_wipeouts: number;
  ac3_wipeouts: number;
}

export interface Wipeout {
  slot: string;
  incident: string;
  kind?: "real" | "total";
  constraint_with?: string;
  detail?: string;
  eliminated?: Record<string, number>;
}

export interface AC3Report {
  summary: AC3Summary;
  wipeouts: Wipeout[];
  unary_wipeouts: Wipeout[];
  domains?: {
    slot: string; incident: string; type: RType; priority: Priority;
    before: number; after: number; eliminated: Record<string, number>;
  }[];
  removal_log?: { slot: string; value: string[] | string; arc_to: string; constraint: string }[];
  problem?: { variables: number; incidents: number; units: number; routing_ms: number; build_ms: number };
}

export type SolverStats = Record<string, number | string | boolean | null>;

export interface RunBrief {
  id: number;
  algorithm: Algorithm;
  seed: number;
  batch_id: string | null;
  created_at: string;
  feasible: boolean;
  committed: boolean;
  metrics: RunMetrics;
  timings: { routing_ms: number; build_ms: number; ac3_ms: number; solver_ms: number; total_ms: number };
  solver_stats: SolverStats;
  ac3: AC3Report;
  violations: { constraint: string; slot: string; detail: string }[];
  params: Record<string, number | null>;
}

export interface AssignmentRow {
  slot_id: string;
  incident: string;
  resource_type: RType;
  priority: Priority;
  rank: number;
  units: string[];
  status: "assigned" | "unassigned";
  travel_minutes: number | null;
  distance_km: number | null;
  cost: number | null;
  domain_size_initial: number;
  domain_size_after_ac3: number | null;
  reason: string;
  run_id?: number;
}

export interface RunDetail extends RunBrief {
  scenario_id: number;
  environment: Record<string, string | number>;
  assignments: AssignmentRow[];
}

export interface AggStat { mean: number; std: number; min?: number; max?: number }
export type Aggregate = Record<string, Record<string, AggStat | number>>;

export interface CompareResult {
  batch_id: string;
  runs: RunBrief[];
  aggregate: Aggregate;
}

export interface Summary {
  scenario: ScenarioBrief;
  incidents_total: number;
  incidents_by_priority: Record<string, Record<string, number>>;
  incidents_by_category: Record<string, number>;
  incidents_by_status: Record<string, number>;
  resources_total: number;
  resources_by_type: Record<string, Record<string, number>>;
  road_conditions: Record<string, number>;
  /** newest run of any kind (proposal, committed or comparison) */
  latest_run: RunBrief | null;
  committed: CommittedState;
  proposal: AllocationProposal | null;
  events: { ts: string; kind: string; message: string }[];
}

/** What the incident/resource tables hold: changed only by committing a run. */
export interface CommittedState {
  run_ids: number[];
  latest_run: RunBrief | null;
  incidents_active: number;
  fully_allocated: number;
  partially_allocated: number;
  unallocated: number;
  open: number;
  /** open + unallocated: incidents the next solve will consider */
  awaiting_allocation: number;
  slots_filled: number;
  slots_total: number;
  units_committed: number;
}

/** Newest uncommitted run created after the last commit. */
export interface AllocationProposal {
  run: RunBrief;
  incidents: number;
  fully_allocated: number;
  partially_allocated: number;
  unallocated: number;
  slots_filled: number;
  slots_total: number;
  units_used: number;
  commit_ready: boolean;
  issues: string[];
}

export interface CandidateRow {
  unit: string;
  base: string;
  base_name: string;
  state: string;
  capabilities: string[];
  team_size: number;
  capacity: number;
  travel_minutes: number | null;
  distance_km: number | null;
  feasible: boolean;
  joint_only: boolean;
  reason: string | null;
}

export interface Candidates {
  incident: string;
  priority: Priority;
  window_minutes: number;
  slots: {
    k: number; type: RType; capabilities: string[]; persons: number; min_capacity: number;
    candidates: CandidateRow[]; feasible_count: number;
  }[];
}

export interface RoutePath {
  label: string;
  minutes: number;
  km: number;
  edges: number;
  coords: [number, number][];
}

export interface RouteResult {
  reachable: boolean;
  selected: RoutePath | null;
  alternate: RoutePath | null;
  nominal: RoutePath | null;
  nominal_blocked: boolean;
  blocked_edges_on_nominal: number;
  note: string;
  unit?: string;
  incident?: string;
  base?: string;
  base_name?: string;
}

export interface NetworkMeta {
  source: string;
  overpass_timestamp_osm_base: string;
  raw_osm_nodes: number;
  raw_osm_ways: number;
  routing_vertices: number;
  routing_edges: number;
  main_scc_vertices: number;
}

export interface GeoJSONFC {
  type: "FeatureCollection";
  features: {
    type: "Feature";
    properties: Record<string, string | number | boolean>;
    geometry: { type: "LineString"; coordinates: [number, number][] };
  }[];
}

export interface ConditionsLayer {
  edges: GeoJSONFC;
  zones: { id: number; kind: string; label: string; lat: number; lon: number; radius_m: number; factor: number; active: boolean }[];
  global_congestion_factor: number;
}

export interface GenerateParams {
  scale: "small" | "medium" | "large";
  seed: number;
  incident_count?: number | null;
  supply_level: "scarce" | "normal" | "ample";
  road_level: "none" | "light" | "heavy";
  arrival_span_minutes?: number | null;
  budget?: number | null;
  name?: string | null;
}

export interface SolveParams {
  algorithm: Algorithm;
  seed: number;
  time_limit_s?: number;
  node_limit?: number;
  max_iterations?: number;
  max_restarts?: number;
}
