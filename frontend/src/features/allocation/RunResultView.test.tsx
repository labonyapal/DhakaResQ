import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import RunResultView from "./RunResultView";
import type { RunDetail } from "../../types/api";

const pri = { incidents: 1, fully_served_within_window: 1, slots: 1, slots_filled: 1 };
const run: RunDetail = {
  id: 7, scenario_id: 1, algorithm: "cbj", seed: 3, batch_id: null, created_at: "", feasible: true, committed: false,
  metrics: {
    solution_found: true, incidents_total: 2, incidents_fully_served: 1, incidents_partial: 0, incidents_unserved: 1,
    incidents_fully_served_pct: 50, slots_total: 2, slots_filled: 1, slots_unmet: 1, slots_filled_pct: 50,
    priority: { super_emergency: pri, emergency: { ...pri, fully_served_within_window: 0, slots_filled: 0 }, less_urgent: { incidents: 0, fully_served_within_window: 0, slots: 0, slots_filled: 0 } },
    unmet_weight: 1, total_travel_minutes: 12, avg_travel_minutes: 12, total_route_km: 4, avg_route_km: 4, total_cost: 14,
    units_used: 1, units_available: 1, utilization_pct: 100, unmet_reason_counts: { "All 1 feasible candidate": 1 },
  },
  timings: { routing_ms: 1, build_ms: 1, ac3_ms: 1, solver_ms: 2, total_ms: 5 },
  solver_stats: { nodes: 4, backjumps: 1 }, ac3: { summary: {} as never, wipeouts: [], unary_wipeouts: [] },
  violations: [], params: { time_limit_s: 10, node_limit: 1000, max_iterations: 100 }, environment: {},
  assignments: [
    { slot_id: "INC-0001/AMB1", incident: "INC-0001", resource_type: "ambulance", priority: "super_emergency", rank: 0, units: ["AMB-HSP01-1"], status: "assigned", travel_minutes: 12, distance_km: 4, cost: 14, domain_size_initial: 1, domain_size_after_ac3: 1, reason: "Selected AMB-HSP01-1" },
    { slot_id: "INC-0002/AMB1", incident: "INC-0002", resource_type: "ambulance", priority: "emergency", rank: 1, units: [], status: "unassigned", travel_minutes: null, distance_km: null, cost: null, domain_size_initial: 1, domain_size_after_ac3: 0, reason: "AC-3 pruned all 1 candidate(s)" },
  ],
};

describe("RunResultView", () => {
  it("shows validation status, unmet demand and the explanation for unassigned slots", () => {
    render(<MemoryRouter><RunResultView run={run} /></MemoryRouter>);
    expect(screen.getByText(/0 hard-constraint violations/)).toBeInTheDocument();
    expect(screen.getAllByText("1/2")).toHaveLength(2); // incidents served + slots filled
    expect(screen.getByText("UNASSIGNED")).toBeInTheDocument();
    expect(screen.getByText(/AC-3 pruned all 1 candidate/)).toBeInTheDocument();
  });
  it("never offers commit for an infeasible run", () => {
    render(<MemoryRouter><RunResultView run={{ ...run, feasible: false }} onCommit={() => {}} /></MemoryRouter>);
    expect(screen.queryByText("Commit allocation")).not.toBeInTheDocument();
  });
});
