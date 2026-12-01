import { useMemo } from "react";
import { api } from "../services/api";
import type { AssignmentRow, Base, RunDetail } from "../types/api";
import { useAsync } from "./useAsync";
import { useScenario } from "./useScenario";

let basesPromise: Promise<Base[]> | null = null;

export function useBases() {
  return useAsync(() => (basesPromise ??= api.bases().catch((e) => { basesPromise = null; throw e; })), []);
}

export type AllocationSource = "committed" | "proposal";
export interface IncidentAllocation { rows: AssignmentRow[]; source: AllocationSource; runId: number | undefined }

/**
 * Per-incident allocation that keeps committed and proposed state apart. Incidents covered by the
 * latest (uncommitted) proposal show its rows as "proposal"; every other incident shows the rows
 * of the committed run that allocated it. Mirrors the backend summary's committed/proposal split.
 */
export function useAllocationView() {
  const { scenarioId, version } = useScenario();
  const data = useAsync(async () => {
    if (scenarioId === null) return null;
    const [committed, summary] = await Promise.all([api.committedAssignments(scenarioId), api.summary(scenarioId)]);
    const proposal = summary.proposal ? await api.run(summary.proposal.run.id) : null;
    return { committed, proposal };
  }, [scenarioId, version]);
  const byInc = useMemo(() => {
    const m = new Map<string, IncidentAllocation>();
    Object.entries(data.data?.committed ?? {}).forEach(([code, rows]) =>
      m.set(code, { rows, source: "committed", runId: rows[0]?.run_id }));
    const prop = data.data?.proposal;
    groupByIncident(prop).forEach((rows, code) => m.set(code, { rows, source: "proposal", runId: prop?.id }));
    return m;
  }, [data.data]);
  const committed = useMemo(() => data.data?.committed ?? {}, [data.data]);
  return { byInc, committed, proposal: data.data?.proposal ?? null, loading: data.loading, error: data.error };
}

function groupByIncident(run: RunDetail | null | undefined) {
  const m = new Map<string, AssignmentRow[]>();
  run?.assignments.forEach((a) => {
    if (!m.has(a.incident)) m.set(a.incident, []);
    m.get(a.incident)!.push(a);
  });
  return m;
}
