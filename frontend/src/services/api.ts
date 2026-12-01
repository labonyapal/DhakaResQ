// Thin typed client for the FastAPI backend. All business logic lives server-side.
import type {
  AC3Report, AssignmentRow, Base, Candidates, CompareResult, ConditionsLayer, GenerateParams, GeoJSONFC, Incident,
  NetworkMeta, Resource, RouteResult, RunBrief, RunDetail, ScenarioBrief, SolveParams, Summary,
} from "../types/api";

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "/api";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      const d = body.detail;
      msg = typeof d === "string" ? d : Array.isArray(d)
        ? d.map((x: { msg: string }) => x.msg).join("; ")
        : d?.message ?? JSON.stringify(d);
    } catch { /* non-JSON error */ }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const patch = <T>(path: string, body: unknown) =>
  request<T>(path, { method: "PATCH", body: JSON.stringify(body) });

function qs(params: Record<string, string | number | undefined | null>): string {
  const p = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return p.length ? "?" + new URLSearchParams(p.map(([k, v]) => [k, String(v)])).toString() : "";
}

export const api = {
  health: () => request<{ status: string; graph_vertices: number }>("/health"),
  networkMeta: () => request<NetworkMeta>("/network/meta"),
  roads: (level: "major" | "tertiary" = "major") => request<GeoJSONFC>(`/network/roads?level=${level}`),
  bases: () => request<Base[]>("/bases"),

  scenarios: () => request<ScenarioBrief[]>("/scenarios"),
  scenarioFiles: () => request<{ files: string[] }>("/scenarios/files"),
  generate: (p: GenerateParams) => post<ScenarioBrief>("/scenarios/generate", p),
  load: (filename: string) => post<ScenarioBrief>("/scenarios/load", { filename }),
  exportScenario: (id: number) => post<{ filename: string }>(`/scenarios/${id}/export`),
  reset: (id: number) => post<ScenarioBrief>(`/scenarios/${id}/reset`),
  deleteScenario: (id: number) => request<void>(`/scenarios/${id}`, { method: "DELETE" }),
  summary: (id: number) => request<Summary>(`/scenarios/${id}/summary`),
  conditions: (id: number) => request<ConditionsLayer>(`/scenarios/${id}/road-conditions`),
  toggleCondition: (cid: number, active: boolean) =>
    patch<{ id: number; active: boolean }>(`/road-conditions/${cid}`, { active }),

  incidents: (id: number, f: { status?: string; priority?: string; category?: string; q?: string } = {}) =>
    request<Incident[]>(`/scenarios/${id}/incidents${qs(f)}`),
  createIncident: (id: number, body: Record<string, unknown>) =>
    post<Incident>(`/scenarios/${id}/incidents`, body),
  updateIncident: (iid: number, body: Record<string, unknown>) => patch<Incident>(`/incidents/${iid}`, body),
  closeIncident: (iid: number) => post<Incident>(`/incidents/${iid}/close`),
  candidates: (id: number, iid: number) => request<Candidates>(`/scenarios/${id}/incidents/${iid}/candidates`),

  resources: (id: number, f: { rtype?: string; state?: string; base_id?: string } = {}) =>
    request<Resource[]>(`/scenarios/${id}/resources${qs(f)}`),
  updateResource: (rid: number, body: Record<string, unknown>) => patch<Resource>(`/resources/${rid}`, body),

  routeForUnit: (id: number, unit_code: string, incident_code: string) =>
    post<RouteResult>(`/scenarios/${id}/route`, { unit_code, incident_code }),

  ac3: (id: number) => post<AC3Report>(`/scenarios/${id}/ac3`),
  solve: (id: number, p: SolveParams) => post<RunDetail>(`/scenarios/${id}/solve`, p),
  compare: (id: number, body: { seeds: number[]; time_limit_s?: number; node_limit?: number; max_iterations?: number; max_restarts?: number }) =>
    post<CompareResult>(`/scenarios/${id}/compare`, body),
  runs: (scenario_id?: number, batch_id?: string, limit = 100) =>
    request<RunBrief[]>(`/runs${qs({ scenario_id, batch_id, limit })}`),
  run: (rid: number) => request<RunDetail>(`/runs/${rid}`),
  batch: (batch_id: string) => request<CompareResult>(`/runs/batches/${batch_id}/aggregate`),
  commit: (rid: number) => post<{ run_id: number; committed: boolean; units_dispatched: number }>(`/runs/${rid}/commit`),
  committedAssignments: (id: number) => request<Record<string, AssignmentRow[]>>(`/scenarios/${id}/committed-assignments`),
};
