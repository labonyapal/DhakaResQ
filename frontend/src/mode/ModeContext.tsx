import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

/** Application mode. Assignment 2 (CSP allocation) is ALWAYS the default; Assignment 3
 *  (adversarial routing) is an optional mode entered only by an explicit user action.
 *  The mode is deliberately NOT persisted, so every fresh start of the app is in Assignment 2. */
export type AppMode = "a2" | "a3";

interface ModeCtx {
  mode: AppMode;
  activateA3: () => void;
  exitA3: () => void;
}

const Ctx = createContext<ModeCtx | null>(null);

export function ModeProvider({ children, initial = "a2" }: { children: ReactNode; initial?: AppMode }) {
  const [mode, setMode] = useState<AppMode>(initial);
  const activateA3 = useCallback(() => setMode("a3"), []);
  const exitA3 = useCallback(() => setMode("a2"), []);
  const value = useMemo(() => ({ mode, activateA3, exitA3 }), [mode, activateA3, exitA3]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useMode(): ModeCtx {
  const v = useContext(Ctx);
  if (!v) throw new Error("useMode must be used inside <ModeProvider>");
  return v;
}

export const MODE_LABEL: Record<AppMode, { short: string; long: string }> = {
  a2: { short: "Assignment 2", long: "CSP Resource Allocation (default)" },
  a3: { short: "Assignment 3", long: "Adversarial Emergency Routing (optional)" },
};
