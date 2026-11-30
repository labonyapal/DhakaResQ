import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../services/api";
import type { ScenarioBrief } from "../types/api";

interface ScenarioCtx {
  scenarios: ScenarioBrief[];
  current: ScenarioBrief | null;
  scenarioId: number | null;
  select: (id: number | null) => void;
  refresh: () => Promise<void>;
  /** bumps whenever scenario data changes (runs, commits, resets) so pages can reload */
  version: number;
  touch: () => void;
  loading: boolean;
  error: string | null;
}

const Ctx = createContext<ScenarioCtx | null>(null);
const KEY = "erc.scenarioId";

function readStored(): number | null {
  try {
    const v = localStorage.getItem(KEY);
    return v ? Number(v) : null;
  } catch {
    return null;
  }
}

export function ScenarioProvider({ children }: { children: ReactNode }) {
  const [scenarios, setScenarios] = useState<ScenarioBrief[]>([]);
  const [scenarioId, setScenarioId] = useState<number | null>(readStored);
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const list = await api.scenarios();
      setScenarios(list);
      setError(null);
      setScenarioId((cur) => (cur !== null && list.some((s) => s.id === cur) ? cur : list[0]?.id ?? null));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    try {
      if (scenarioId === null) localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, String(scenarioId));
    } catch { /* storage unavailable */ }
  }, [scenarioId]);

  const value = useMemo<ScenarioCtx>(() => ({
    scenarios,
    current: scenarios.find((s) => s.id === scenarioId) ?? null,
    scenarioId,
    select: setScenarioId,
    refresh,
    version,
    touch: () => setVersion((v) => v + 1),
    loading,
    error,
  }), [scenarios, scenarioId, refresh, version, loading, error]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useScenario(): ScenarioCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("useScenario must be used inside ScenarioProvider");
  return c;
}
