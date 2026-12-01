import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { IntegratedAllocations, IntegratedResult, IntegratedSourceScenario } from "../../types/a3";

// Leaflet cannot render in jsdom; the map is not what is under test here.
vi.mock("../../map/AdversarialMap", () => ({
  default: (p: { source?: [number, number] | null; target?: [number, number] | null }) =>
    <div data-testid="map">map {p.source?.join(",")} → {p.target?.join(",")}</div>,
  MapLegend: () => null,
}));

const sources: IntegratedSourceScenario[] = [{
  id: 4, name: "small-21", scale: "small", incidents: 25, committed_runs: [9],
  runs: [{ id: 9, algorithm: "backtracking", committed: true, feasible: true, created_at: "", slots_filled: 50 }],
}];

const unit = {
  code: "AMB-HSP-12-3", rtype: "ambulance" as const, state: "assigned", base_id: "HSP-12", base_name: "Dhaka Medical",
  base_kind: "hospital", base_source: "OSM", base_latlon: [23.7255, 90.3976] as [number, number], node: 111,
  node_latlon: [23.72551, 90.39761] as [number, number], capabilities: ["ALS"], team_size: 0, capacity: 1,
};
const incident = {
  code: "INC-0002", category: "medical", severity: 3, priority: "super_emergency" as const, status: "allocated",
  location_label: "", latlon: [23.782751, 90.37543] as [number, number], node: 34234,
  node_latlon: [23.782751, 90.37543] as [number, number], reported_minute: 1.5, service_minutes: 25, window_minutes: 30,
  requirements: [],
};
const unit2 = { ...unit, code: "AMB-HSP-24-2", base_id: "HSP-24", base_name: "Square Hospital", node: 222, node_latlon: [23.7525, 90.3815] as [number, number] };
const fireUnit = { ...unit, code: "FIRE-FST-03-1", rtype: "fire" as const, base_id: "FST-03", base_name: "Tejgaon Fire Station", node: 333, node_latlon: [23.7601, 90.3922] as [number, number] };
const incident3 = { ...incident, code: "INC-0003", category: "fire", priority: "emergency" as const, node: 4444, node_latlon: [23.7702, 90.4011] as [number, number], window_minutes: 60 };
const allocations: IntegratedAllocations = {
  scenario: { id: 4, name: "small-21" }, simulated: true,
  source: { kind: "committed", run_ids: [9], label: "Committed (dispatched) assignments" },
  emergencies: [{
    incident, slots: [{
      slot_id: "INC-0002/AMB1", resource_type: "ambulance", status: "assigned", a2_travel_minutes: 27.42,
      a2_distance_km: 9.1, a2_reason: "Selected", run_id: 9, units: [unit],
    }, {
      slot_id: "INC-0002/AMB2", resource_type: "ambulance", status: "assigned", a2_travel_minutes: 21.1,
      a2_distance_km: 7.2, a2_reason: "Selected", run_id: 9, units: [unit2],
    }],
  }, {
    incident: incident3, slots: [{
      slot_id: "INC-0003/FIRE1", resource_type: "fire", status: "assigned", a2_travel_minutes: 15.8,
      a2_distance_km: 6, a2_reason: "Selected", run_id: 9, units: [fireUnit],
    }],
  }],
};

const stats = { algorithm: "alphabeta", nodes_visited: 40, nodes_expanded: 20, terminal_evals: 10, max_depth: 2, depth_limit: 2, runtime_ms: 12, pruned_branches: 5, pruning_pct: 20, rollouts: 0, rollout_steps: 0 };
const turns = [
  { turn: 1, player: "MAX", algorithm: "alphabeta", position: 111, action: "MAX:select_route:e1", kind: "select_route", first_edge: 1,
    estimated_utility: -50, planned_route_estimated_cost: 50, planned_route_actual_cost: 52, leg_actual_cost: 5, leg_reported_cost: 5,
    leg_km: 0.6, misreported_segments_driven: [], stats, search_completed: true, note: "", root: [],
    leg_coords: [[23.7255, 90.3976], [23.73, 90.39]], planned_route_coords: [[23.7255, 90.3976], [23.78, 90.375]], alternatives: [],
    position_after: 5, position_after_latlon: [23.73, 90.39], overrides_after: [] },
  { turn: 1, player: "MIN", policy: "greedy", action: "MIN:block_road:e7", kind: "block_road", label: "Block a road", layer: "actual+reported",
    edge: 7, edges: [7], variant: null, edge_name: "Kazi Nazrul Islam Ave", misleading: false, overrides_after: [], edge_coords: [[[23.74, 90.39], [23.75, 90.39]]] },
];
const episode = {
  run_id: 0, result_source: "live", graph: { name: "full" }, scenario: { key: "combined" }, algorithm: "alphabeta", algorithm_label: "Alpha-Beta pruning",
  search_config: {}, game_config: {}, weights: {}, disruption_policy: "greedy", seed: 1,
  source_latlon: [23.72551, 90.39761], target_latlon: [23.782751, 90.37543], termination: "destination", reached_destination: true, turns,
  final_route: { coords: [], km: 9, actual_cost: 60, estimated_cost: 55, estimation_gap: 5, actual_minutes: 48, actual_utility: -60, estimated_utility: -55 },
  initial_plan: null, reroutes: 1, disruptions: { block_road: 1 }, misreported_segments_driven: [],
  totals: { decisions: 3, nodes_visited: 120, nodes_expanded: 60, terminal_evals: 30, pruned_branches: 9, rollouts: 0, runtime_ms: 35, graph_searches: 4, incomplete_searches: 0 },
  wall_ms: 40,
};
const result = {
  run_id: 77, result_source: "live", mode: "integrated", scenario: { id: 4, name: "small-21" },
  allocation_source: allocations.source, incident, disruption_scenario: { key: "combined" }, policy: "greedy", seed: 1,
  algorithms: ["alphabeta"], depth: 3, rollouts: 200, a2_closures_carried: 6, turnout_minutes: 2, emergency_status: "at_risk", wall_ms: 900,
  comparison: [],
  vehicles: [{
    slot_id: "INC-0002/AMB1", resource_type: "ambulance", unit, joint_with: [],
    a2: { travel_minutes: 27.42, distance_km: 9.1, reason: "Selected", run_id: 9 }, source_node: 111, target_node: 34234,
    baseline: { algorithm: "alphabeta", termination: "destination", reached_destination: true, final_route: { ...episode.final_route, coords: [] }, reroutes: 0, arrival_minutes: 42 },
    algorithms: {
      alphabeta: {
        episode,
        completion: { status: "late", reason: "Disruptions added 8.0 min", a2_planned_arrival_minutes: 27.42, disruption_delay_minutes: 8,
          projected_arrival_minutes: 35.42, window_minutes: 30, sim_arrival_minutes: 50, sim_baseline_arrival_minutes: 42, termination: "destination", needs_reassignment: true },
        reassignment: { evaluated: true, persisted: false, committed: false, interface: "Assignment 2 CSP pipeline", algorithm: "backtracking", feasible: true,
          recommendation: "reassign", excluded_units: ["AMB-HSP-12-3"], learned_closures: 2, units_available: 4, runtime_ms: 250,
          slots: [{ slot_id: "INC-0002/AMB1", units: ["AMB-HSP-08-1"], status: "assigned", travel_minutes: 14.2, distance_km: 5, reason: "Selected AMB-HSP-08-1", domain_size_initial: 3, domain_size_after_ac3: 3 }] },
        adversary_decisions: [{ turn: 1, action: "block_road", label: "Block a road", variant: null, road: "Kazi Nazrul Islam Ave", layer: "actual+reported", misleading: false, stretch_m: 120 }],
        coordinator_decisions: [{ turn: 1, decision: "select_route", estimated_utility: -50, planned_estimated_cost: 50, planned_actual_cost: 52, leg_km: 0.6, nodes_visited: 40, runtime_ms: 12, drove_misreported: 0, position_after_latlon: [23.73, 90.39] },
          { turn: 2, decision: "reroute", estimated_utility: -58, planned_estimated_cost: 58, planned_actual_cost: 60, leg_km: 0.6, nodes_visited: 40, runtime_ms: 12, drove_misreported: 0, position_after_latlon: [23.74, 90.38] }],
        disruption_events: [{ turn: 1, action: "block_road", label: "Block a road", variant: null, road: "Kazi Nazrul Islam Ave", layer: "actual+reported", misleading: false, stretch_m: 120 }],
        rerouting_history: [{ turn: 2, decision: "reroute", estimated_utility: -58, planned_estimated_cost: 58, planned_actual_cost: 60, leg_km: 0.6, nodes_visited: 40, runtime_ms: 12, drove_misreported: 0, position_after_latlon: [23.74, 90.38],
          after_disruption: { turn: 1, action: "block_road", label: "Block a road", variant: null, road: "Kazi Nazrul Islam Ave", layer: "actual+reported", misleading: false, stretch_m: 120 }, route_coords: [] }],
      },
    },
  }],
} as unknown as IntegratedResult;

const api = vi.hoisted(() => ({
  meta: vi.fn(), roads: vi.fn(), snap: vi.fn(), episode: vi.fn(),
  integratedSources: vi.fn(), integratedAllocations: vi.fn(), integratedRoads: vi.fn(), integratedSimulate: vi.fn(),
}));
vi.mock("../../services/a3api", () => ({ a3api: api }));
vi.mock("../../services/api", () => ({ api: { scenarios: vi.fn().mockResolvedValue([{ id: 4 }, { id: 5 }]) } }));

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
  api.meta.mockResolvedValue({ graphs: [], scenarios: [{ key: "combined", letter: "H", title: "Combined disruptions", description: "", profile: "combined", allowed_actions: [], max_blocks: 2 }] });
  api.roads.mockResolvedValue({ edges: [], source_latlon: [23.7571, 90.3897], target_latlon: [23.7807, 90.4163], leg_m_default: 600 });
  api.integratedSources.mockResolvedValue(sources);
  api.integratedAllocations.mockResolvedValue(allocations);
  api.integratedRoads.mockResolvedValue({ edges: [], a2_closures: [], source_latlon: unit.node_latlon, target_latlon: incident.node_latlon });
  api.integratedSimulate.mockResolvedValue(result);
});

async function renderA3(path: string) {
  const { default: A3GamePage } = await import("./A3GamePage");
  const { ScenarioProvider } = await import("../../hooks/useScenario");
  return render(<ScenarioProvider><MemoryRouter initialEntries={[path]}><Routes><Route path="/a3" element={<A3GamePage />} /></Routes></MemoryRouter></ScenarioProvider>);
}

describe("Assignment 3 modes", () => {
  it("keeps the standalone routing simulation as the default mode", async () => {
    await renderA3("/a3");
    expect(screen.getByRole("tab", { name: "Standalone Routing Simulation" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Adversarial game console")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pick source on map" })).toBeInTheDocument();
    expect(api.integratedSources).not.toHaveBeenCalled();
  });

  it("switches to the integrated mode", async () => {
    await renderA3("/a3");
    fireEvent.click(screen.getByRole("tab", { name: "Integrated Emergency Simulation" }));
    expect(await screen.findByText("Integrated emergency simulation")).toBeInTheDocument();
    expect(screen.queryByText("Adversarial game console")).toBeNull();
  });
});

describe("Integrated Emergency Simulation", () => {
  it("fills source and destination from the Assignment 2 allocation and runs without manual endpoints", async () => {
    await renderA3("/a3?mode=integrated");
    const row = await screen.findByRole("cell", { name: "INC-0002" });
    expect(api.integratedAllocations).toHaveBeenCalledWith(4, null); // committed assignments
    expect(screen.queryByRole("button", { name: /Pick source/ })).toBeNull();
    fireEvent.click(row);

    // the allocation under simulation is named explicitly
    const bar = screen.getByTestId("focus-bar");
    expect(within(bar).getByText("Now simulating")).toBeInTheDocument();
    expect((within(bar).getByLabelText("Emergency") as HTMLSelectElement).value).toBe("INC-0002");
    expect((within(bar).getByLabelText("Allocated resource") as HTMLSelectElement).value).toBe("AMB-HSP-12-3");
    expect(within(bar).getByText("(23.72551, 90.39761)")).toBeInTheDocument(); // source = unit base vertex
    expect(within(bar).getByText("(23.78275, 90.37543)")).toBeInTheDocument(); // destination = incident vertex
    expect(screen.getByText(/has not been simulated yet/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Simulate AMB-HSP-12-3 (3 algorithms)" }));
    await waitFor(() => expect(api.integratedSimulate).toHaveBeenCalledTimes(1));
    const body = api.integratedSimulate.mock.calls[0][0];
    expect(body).toMatchObject({ scenario_id: 4, run_id: null, incident_code: "INC-0002", units: ["AMB-HSP-12-3"] });
    expect(body).not.toHaveProperty("source");
    expect(body).not.toHaveProperty("target");

    expect(await screen.findByText("Late (window missed)")).toBeInTheDocument();
    expect(screen.getByText("Reassign – a replacement unit is available")).toBeInTheDocument();
    expect(screen.getByText("AMB-HSP-08-1")).toBeInTheDocument();
    expect(screen.getByText("RECOMMENDATION · NOT COMMITTED")).toBeInTheDocument();
    const reroutes = screen.getByText("Rerouting history").closest("section") as HTMLElement;
    expect(within(reroutes).getByText(/Block a road \(turn 1\)/)).toBeInTheDocument();
    expect(screen.getByText("Where MIN disrupted (1)")).toBeInTheDocument();
    expect(screen.getByTestId("map").textContent).toContain("23.72551,90.39761");

    // jump to the MIN turn: the disruption is called out with its location
    fireEvent.click(screen.getByRole("button", { name: "Last step" }));
    const callout = screen.getByRole("status");
    expect(callout.textContent).toContain("MIN is disrupting here (D1)");
    expect(callout.textContent).toContain("Kazi Nazrul Islam Ave");
    expect(callout.textContent).toContain("23.74000, 90.39000");
  });

  it("switches to another emergency or allocated resource and keeps earlier results", async () => {
    await renderA3("/a3?mode=integrated");
    fireEvent.click(await screen.findByRole("cell", { name: "INC-0002" }));
    fireEvent.click(screen.getByRole("button", { name: "Simulate AMB-HSP-12-3 (3 algorithms)" }));
    expect(await screen.findByText("Late (window missed)")).toBeInTheDocument();
    const bar = screen.getByTestId("focus-bar");

    // another resource of the same emergency
    fireEvent.click(within(bar).getByRole("button", { name: "Next resource" }));
    expect((within(bar).getByLabelText("Allocated resource") as HTMLSelectElement).value).toBe("AMB-HSP-24-2");
    expect(within(bar).getByText(/Square Hospital/)).toBeInTheDocument();
    expect(screen.getByText(/has not been simulated yet/).textContent).toContain("AMB-HSP-24-2");

    // another emergency
    fireEvent.change(within(bar).getByLabelText("Emergency"), { target: { value: "INC-0003" } });
    expect((within(bar).getByLabelText("Allocated resource") as HTMLSelectElement).value).toBe("FIRE-FST-03-1");
    expect(within(bar).getByText(/Tejgaon Fire Station/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Simulate FIRE-FST-03-1 (3 algorithms)" })).toBeInTheDocument();

    // back to the first allocation: the stored result is shown again without re-running
    fireEvent.click(within(bar).getByRole("button", { name: "Previous emergency" }));
    expect((within(bar).getByLabelText("Allocated resource") as HTMLSelectElement).value).toBe("AMB-HSP-12-3");
    expect(await screen.findByText("Late (window missed)")).toBeInTheDocument();
    expect(api.integratedSimulate).toHaveBeenCalledTimes(1);
  });
});

describe("integrated map helpers", () => {
  it("places a numbered marker for every MIN disruption and every reroute", async () => {
    const { disruptionMarks, reroutePoints, stepCaption } = await import("./integratedModel");
    const ep = {
      ...episode,
      turns: [...turns, { ...turns[0], turn: 2, kind: "reroute", position_after_latlon: [23.75, 90.38] },
        { ...turns[1], turn: 2, kind: "false_congestion", misleading: true, edge_name: "Mirpur Rd", edge_coords: [[[23.70, 90.37], [23.71, 90.37], [23.72, 90.37]]] },
        { ...turns[1], turn: 3, kind: "no_disruption", edge_coords: undefined }],
    } as unknown as Parameters<typeof disruptionMarks>[0];
    const marks = disruptionMarks(ep);
    expect(marks.map((m) => [m.n, m.step, m.kind, m.road])).toEqual([[1, 2, "block_road", "Kazi Nazrul Islam Ave"], [2, 4, "false_congestion", "Mirpur Rd"]]);
    expect(marks[0].point).toEqual([23.74, 90.39]);
    expect(marks[1].point).toEqual([23.71, 90.37]);
    expect(marks[0].color).toBe("#ef4444");
    expect(marks[1].misleading && !marks[1].physical).toBe(true);
    expect(reroutePoints(ep)).toEqual([{ step: 3, turn: 2, kind: "reroute", point: [23.73, 90.39] }]);
    expect(stepCaption(ep, 0)).toMatch(/Initial state/);
    expect(stepCaption(ep, 2)).toContain("Block a road on Kazi Nazrul Islam Ave");
  });
});

describe("Integrated mode: assigned incidents list", () => {
  const noCommit: IntegratedSourceScenario = { id: 5, name: "Large seed 45", scale: "large", incidents: 275, committed_runs: [],
    runs: [{ id: 128, algorithm: "min_conflicts", committed: false, feasible: true, created_at: "", slots_filled: 391 }] };

  it("shows each assigned incident with type, priority, resource, source and destination, and starts its simulation", async () => {
    await renderA3("/a3?mode=integrated");
    const table = await screen.findByRole("table", { name: "Assigned incidents" });
    const headers = within(table).getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(expect.arrayContaining(["Incident ID", "Type", "Priority", "Assigned resource ID", "Resource source location", "Emergency destination"]));
    const row = within(table).getByRole("cell", { name: "INC-0002" }).closest("tr") as HTMLElement;
    expect(within(row).getByText("medical")).toBeInTheDocument();
    expect(within(row).getByText("Super-emergency")).toBeInTheDocument();
    expect(within(row).getByText("AMB-HSP-12-3")).toBeInTheDocument();
    expect(within(row).getByText("AMB-HSP-24-2")).toBeInTheDocument();
    expect(within(row).getByText("(23.72551, 90.39761)")).toBeInTheDocument();
    expect(within(row).getByText("23.78275, 90.37543")).toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "Simulate INC-0002" }));
    await waitFor(() => expect(api.integratedSimulate).toHaveBeenCalledTimes(2)); // both assigned resources
    expect(api.integratedSimulate.mock.calls.map((c) => c[0].units)).toEqual([["AMB-HSP-12-3"], ["AMB-HSP-24-2"]]);
    expect(api.integratedSimulate.mock.calls[0][0].incident_code).toBe("INC-0002");
  });

  it("defaults to the scenario active in Assignment 2 and explains when nothing is committed", async () => {
    localStorage.setItem("erc.scenarioId", "5");
    api.integratedSources.mockResolvedValue([noCommit, ...sources]);
    api.integratedAllocations.mockImplementation(async (sid: number, rid: number | null) =>
      sid === 5 && rid === null ? { ...allocations, scenario: { id: 5, name: "Large seed 45" }, emergencies: [] } : allocations);
    await renderA3("/a3?mode=integrated");

    const alert = await screen.findByRole("alert");
    expect(api.integratedAllocations).toHaveBeenCalledWith(5, null);
    expect(alert.textContent).toContain("No committed CSP assignments in scenario #5");
    expect(alert.textContent).toContain("1 stored CSP run, but none was committed");
    expect((screen.getByLabelText("Assignment 2 scenario") as HTMLSelectElement).selectedOptions[0].textContent).toContain("active in Assignment 2");

    fireEvent.click(within(alert).getByRole("button", { name: /Use newest run #128/ }));
    await waitFor(() => expect(api.integratedAllocations).toHaveBeenCalledWith(5, 128));
    expect(await screen.findByRole("table", { name: "Assigned incidents" })).toBeInTheDocument();
  });

  it("offers a scenario that does have a committed allocation", async () => {
    localStorage.setItem("erc.scenarioId", "5");
    api.integratedSources.mockResolvedValue([noCommit, ...sources]);
    api.integratedAllocations.mockImplementation(async (sid: number) =>
      sid === 5 ? { ...allocations, scenario: { id: 5, name: "Large seed 45" }, emergencies: [] } : allocations);
    await renderA3("/a3?mode=integrated");
    const alert = await screen.findByRole("alert");
    fireEvent.click(within(alert).getByRole("button", { name: /#4 · small-21 \(committed run #9\)/ }));
    await waitFor(() => expect(api.integratedAllocations).toHaveBeenCalledWith(4, null));
    expect(await screen.findByRole("cell", { name: "INC-0002" })).toBeInTheDocument();
  });
});
