import { useMemo } from "react";
import { api } from "../services/api";
import type { AssignmentRow, Base, RunDetail } from "../types/api";
import { useAsync } from "./useAsync";
import { useScenario } from "./useScenario";

let basesPromise: Promise<Base[]> | null = null;

export function useBases() {
  return useAsync(() => (basesPromise ??= api.bases().catch((e) => { basesPromise = null; throw e; })), []);
}

/** The most recent allocation run for the current scenario (full detail). */
export function useLatestRun() {
  const { scenarioId, version } = useScenario();
  return useAsync<RunDetail | null>(
    () => (scenarioId === null ? null : api.runs(scenarioId, undefined, 1)
      .then((rs) => (rs.length ? api.run(rs[0].id) : null))),
    [scenarioId, version],
  );
}

export function useAssignmentsByIncident(run: RunDetail | null | undefined) {
  return useMemo(() => {
    const m = new Map<string, AssignmentRow[]>();
    run?.assignments.forEach((a) => {
      if (!m.has(a.incident)) m.set(a.incident, []);
      m.get(a.incident)!.push(a);
    });
    return m;
  }, [run]);
}
