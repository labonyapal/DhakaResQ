// Assignment 3 API client (all endpoints under /api/a3). Search runs on the backend only.
import type {
  A3Meta, Benchmarks, DecisionParams, DecisionResult, EpisodeParams, EpisodeResult, IntegratedAllocations,
  IntegratedParams, IntegratedResult, IntegratedRoadsPayload, IntegratedSourceScenario, RoadsPayload, RunBriefA3,
} from "../types/a3";

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/a3${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      const d = body.detail;
      msg = typeof d === "string" ? d : Array.isArray(d) ? d.map((x: { msg: string }) => x.msg).join("; ") : JSON.stringify(d);
    } catch { /* non-JSON */ }
    throw new Error(msg);
  }
  return res.json();
}

const post = <T>(path: string, body: unknown) => req<T>(path, { method: "POST", body: JSON.stringify(body) });

export const a3api = {
  status: () => req<{ loaded_graphs: string[]; precomputed_benchmarks_available: boolean }>("/status"),
  meta: () => req<A3Meta>("/meta"),
  roads: (graph: string, scenario: string, seed: number, src?: [number, number] | null, dst?: [number, number] | null) => {
    const p = new URLSearchParams({ scenario, seed: String(seed) });
    if (src) { p.set("src_lat", String(src[0])); p.set("src_lon", String(src[1])); }
    if (dst) { p.set("dst_lat", String(dst[0])); p.set("dst_lon", String(dst[1])); }
    return req<RoadsPayload>(`/graphs/${encodeURIComponent(graph)}/roads?${p}`);
  },
  snap: (graph: string, lat: number, lon: number) =>
    post<{ node: number; lat: number; lon: number; distance_m: number }>("/snap", { graph, lat, lon }),
  episode: (p: EpisodeParams) => post<EpisodeResult>("/episodes", p),
  decision: (p: DecisionParams) => post<DecisionResult>("/decisions", p),
  runs: () => req<RunBriefA3[]>("/runs?limit=30"),
  benchmarks: () => req<Benchmarks>("/benchmarks"),

  // Integrated Emergency Simulation: Assignment 2 allocation results are READ, never written.
  integratedSources: () => req<IntegratedSourceScenario[]>("/integrated/sources"),
  integratedAllocations: (scenarioId: number, runId: number | null) =>
    req<IntegratedAllocations>(`/integrated/scenarios/${scenarioId}/allocations${runId ? `?run_id=${runId}` : ""}`),
  integratedRoads: (p: { scenario_id: number; run_id: number | null; incident_code: string; unit: string; disruption_scenario: string; seed: number; carry_a2_closures: boolean }) =>
    post<IntegratedRoadsPayload>("/integrated/roads", p),
  integratedSimulate: (p: IntegratedParams) => post<IntegratedResult>("/integrated/simulate", p),
};
