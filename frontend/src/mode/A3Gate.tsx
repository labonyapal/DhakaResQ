import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "../components/ui";
import { useMode } from "./ModeContext";

/** Assignment 3 pages render only after the user explicitly activates Assignment 3. */
export default function A3Gate({ children }: { children: ReactNode }) {
  const { mode, activateA3 } = useMode();
  const nav = useNavigate();
  if (mode === "a3") return <>{children}</>;
  return (
    <div className="grid h-full place-items-center p-6">
      <div className="max-w-lg rounded-xl border border-violet-400/40 bg-ink-900/80 p-6 text-center">
        <div className="text-[11px] font-bold uppercase tracking-widest text-violet-300">Optional mode · inactive</div>
        <h1 className="mt-2 text-lg font-semibold">Assignment 3 – Adversarial Emergency Routing</h1>
        <p className="mt-2 text-sm text-ink-300">
          The application runs <b>Assignment 2 (CSP resource allocation)</b> by default. Assignment 3 is a separate,
          optional mode with its own game, algorithms (Minimax, Alpha-Beta, MCTS), metrics and results.
        </p>
        <div className="mt-4 flex justify-center gap-2">
          <Button variant="ghost" onClick={() => nav("/")}>Stay in Assignment 2</Button>
          <Button variant="primary" onClick={activateA3}>Activate Assignment 3</Button>
        </div>
      </div>
    </div>
  );
}
