import { useState, type ReactNode } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useScenario } from "../hooks/useScenario";
import { Select, SimBadge, cx } from "./ui";

const NAV: { to: string; label: string; icon: ReactNode }[] = [
  { to: "/", label: "Operations", icon: <Icon d="M3 13h8V3H3zm10 8h8V11h-8zM3 21h8v-6H3zm10-18v6h8V3z" /> },
  { to: "/map", label: "Incident map", icon: <Icon d="M9 3 3 5v16l6-2 6 2 6-2V3l-6 2zm0 0v16m6-14v16" /> },
  { to: "/incidents", label: "Incidents", icon: <Icon d="M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z" /> },
  { to: "/resources", label: "Resources", icon: <Icon d="M3 7h13v10H3zM16 10h3l2 3v4h-5M7 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm10 0a2 2 0 1 0 0-4 2 2 0 0 0 0 4z" /> },
  { to: "/allocation", label: "Allocation & CSP", icon: <Icon d="M4 6h16M4 12h10M4 18h6m8-4 3 3-3 3" /> },
  { to: "/dispatch", label: "Dispatch routes", icon: <Icon d="M5 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zm14-10a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM7 17h6a4 4 0 0 0 0-8h-2a4 4 0 0 1 0-8h6" /> },
  { to: "/comparison", label: "Algorithm comparison", icon: <Icon d="M4 20V10m6 10V4m6 16v-7m4 7H2" /> },
];

function Icon({ d }: { d: string }) {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={d} />
    </svg>
  );
}

export default function Layout() {
  const { scenarios, scenarioId, select, current, error } = useScenario();
  const [open, setOpen] = useState(false);

  return (
    <div className="flex h-full min-h-0">
      <aside
        className={cx(
          "fixed inset-y-0 left-0 z-[1100] w-60 shrink-0 border-r border-ink-700 bg-ink-900 transition-transform lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex h-14 items-center gap-2.5 border-b border-ink-700 px-4">
          <div className="grid h-8 w-8 place-items-center rounded-lg bg-ink-800 ring-1 ring-ink-600">
            <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden><path d="M12 4v16M4 12h16" stroke="#f43f5e" strokeWidth="3.5" strokeLinecap="round" /></svg>
          </div>
          <div className="leading-tight">
            <div className="text-sm font-semibold">Dhaka ERC</div>
            <div className="text-[10px] uppercase tracking-widest text-ink-400">CSP coordination sim</div>
          </div>
        </div>
        <nav className="flex flex-col gap-0.5 p-2" aria-label="Main">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.to === "/"}
              onClick={() => setOpen(false)}
              className={({ isActive }) => cx(
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                isActive ? "bg-ink-800 text-ink-100 ring-1 ring-ink-600" : "text-ink-300 hover:bg-ink-850 hover:text-ink-100",
              )}
            >
              {n.icon}
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="absolute inset-x-0 bottom-0 border-t border-ink-700 p-3 text-[11px] leading-relaxed text-ink-400">
          Academic simulation &amp; decision-support prototype. <b className="text-ink-300">Not</b> connected to any
          emergency service. Road data © OpenStreetMap contributors.
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-[1050] bg-black/50 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-ink-700 bg-ink-900/70 px-4 backdrop-blur">
          <button className="rounded-md p-1.5 text-ink-300 hover:bg-ink-800 lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
            <Icon d="M4 6h16M4 12h16M4 18h16" />
          </button>
          <SimBadge />
          <div className="hidden truncate text-xs text-ink-400 md:block">
            {current ? `${current.incident_count} incidents · ${current.resource_count} units · seed ${current.seed}` : "No scenario loaded"}
          </div>
          <div className="ml-auto flex items-center gap-2">
            <label htmlFor="scenario-select" className="hidden text-xs text-ink-400 sm:block">Scenario</label>
            <Select
              id="scenario-select"
              className="max-w-[16rem] sm:max-w-[22rem]"
              value={scenarioId ?? ""}
              onChange={(e) => select(e.target.value ? Number(e.target.value) : null)}
            >
              {scenarios.length === 0 && <option value="">— none —</option>}
              {scenarios.map((s) => (
                <option key={s.id} value={s.id}>#{s.id} · {s.name}</option>
              ))}
            </Select>
          </div>
        </header>
        {error && (
          <div className="border-b border-rose-500/40 bg-rose-500/10 px-4 py-2 text-sm text-rose-200">
            Backend unreachable: {error}. Start the API with <code className="font-mono">uvicorn app.main:app --port 8000</code>.
          </div>
        )}
        <main className="min-h-0 flex-1 overflow-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
