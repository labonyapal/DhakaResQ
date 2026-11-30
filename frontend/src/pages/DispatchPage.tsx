import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useAsync } from "../hooks/useAsync";
import { useBases } from "../hooks/useData";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { AssignmentRow, RouteResult } from "../types/api";
import { ALGO_LABEL, RTYPE_COLOR, fmt } from "../types/labels";
import DhakaMap, { type MapRoute } from "../map/DhakaMap";
import NoScenario from "../features/NoScenario";
import { Empty, ErrorBanner, Input, PriorityBadge, Select, SimBadge, Spinner, TypeBadge, cx } from "../components/ui";

export default function DispatchPage() {
  const { scenarioId, version } = useScenario();
  const [params, setParams] = useSearchParams();
  const runParam = params.get("run");
  const [filter, setFilter] = useState(params.get("incident") ?? "");
  const [sel, setSel] = useState<AssignmentRow | null>(null);
  const [unitIdx, setUnitIdx] = useState(0);

  const runList = useAsync(() => (scenarioId === null ? null : api.runs(scenarioId, undefined, 50)), [scenarioId, version]);
  const runId = runParam ? Number(runParam) : runList.data?.[0]?.id;
  const run = useAsync(() => (runId ? api.run(runId) : null), [runId]);
  const incidents = useAsync(() => (scenarioId === null ? null : api.incidents(scenarioId)), [scenarioId, version]);
  const conditions = useAsync(() => (scenarioId === null ? null : api.conditions(scenarioId)), [scenarioId, version]);
  const bases = useBases();

  const assigned = useMemo(() => (run.data?.assignments ?? [])
    .filter((a) => a.status === "assigned" && (!filter || a.incident.includes(filter.toUpperCase()) || a.units.join(" ").includes(filter.toUpperCase()))), [run.data, filter]);

  useEffect(() => {
    if (assigned.length && (!sel || !assigned.some((a) => a.slot_id === sel.slot_id))) { setSel(assigned[0]); setUnitIdx(0); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assigned]);

  const unit = sel?.units[unitIdx];
  const route = useAsync<RouteResult>(
    () => (scenarioId !== null && sel && unit ? api.routeForUnit(scenarioId, unit, sel.incident) : null),
    [scenarioId, sel?.slot_id, unit],
  );

  if (scenarioId === null) return <NoScenario />;
  const inc = incidents.data?.find((i) => i.code === sel?.incident);
  const r = route.data;
  const routes: MapRoute[] = [];
  if (r?.nominal && r.nominal_blocked) routes.push({ coords: r.nominal.coords, color: "#ef4444", dashed: true, weight: 3, label: "Preferred free-flow route – BLOCKED by simulated closure" });
  if (r?.alternate) routes.push({ coords: r.alternate.coords, color: "#9fb0c8", dashed: true, weight: 4, label: `Alternate route · ${r.alternate.minutes.toFixed(1)} min` });
  if (r?.selected) routes.push({ coords: r.selected.coords, color: sel ? RTYPE_COLOR[sel.resource_type] : "#60a5fa", weight: 6, label: `Selected route · ${r.selected.minutes.toFixed(1)} min` });
  const base = bases.data?.find((b) => b.id === r?.base);

  return (
    <div className="flex h-full min-h-[600px] flex-col lg:flex-row">
      <aside className="flex w-full shrink-0 flex-col border-r border-ink-700 bg-ink-900 lg:w-[360px]">
        <div className="flex flex-col gap-2 border-b border-ink-700 p-3">
          <h1 className="text-base font-semibold">Dispatch &amp; route details</h1>
          <Select value={runId ?? ""} onChange={(e) => setParams(e.target.value ? { run: e.target.value } : {})} aria-label="Run">
            {runList.data?.length === 0 && <option value="">No runs yet</option>}
            {runList.data?.map((x) => <option key={x.id} value={x.id}>Run #{x.id} · {ALGO_LABEL[x.algorithm]}{x.committed ? " · committed" : ""}</option>)}
          </Select>
          <Input placeholder="Filter by incident or unit" value={filter} onChange={(e) => setFilter(e.target.value)} />
          <div className="text-[11px] text-ink-400">{assigned.length} dispatched slot(s)</div>
        </div>
        <ul className="min-h-0 flex-1 overflow-auto">
          {run.loading && <li className="p-3"><Spinner small /></li>}
          {assigned.map((a) => (
            <li key={a.slot_id}>
              <button onClick={() => { setSel(a); setUnitIdx(0); }}
                className={cx("w-full border-b border-ink-800 px-3 py-2 text-left text-xs hover:bg-ink-850", sel?.slot_id === a.slot_id && "bg-ink-800")}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono">{a.slot_id}</span>
                  <span className="tabular text-ink-300">{fmt.min(a.travel_minutes)}</span>
                </div>
                <div className="mt-0.5 font-mono" style={{ color: RTYPE_COLOR[a.resource_type] }}>{a.units.join(" + ")}</div>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <div className="relative min-h-[420px] flex-1">
        <DhakaMap
          incidents={inc ? [inc] : []}
          bases={base ? [base] : []}
          conditions={conditions.data}
          routes={routes}
          selectedIncident={inc?.code}
          fitBounds={r?.selected?.coords}
          showRoadsDefault={false}
        />
        <div className="pointer-events-none absolute left-14 top-3 z-[500] flex items-center gap-2 rounded-lg border border-ink-700 bg-ink-900/90 px-3 py-1.5 text-xs">
          <SimBadge /> Simulated dispatch: no real vehicle is tracked
          {route.loading && <Spinner small />}
        </div>
      </div>

      <aside className="w-full shrink-0 overflow-auto border-l border-ink-700 bg-ink-900 p-4 text-sm lg:w-[360px]">
        <ErrorBanner error={run.error ?? route.error} />
        {!sel ? <Empty title="No dispatched slot">Run an allocation first, then pick a dispatched slot.</Empty> : (
          <div className="flex flex-col gap-4">
            <div>
              <div className="text-[11px] uppercase tracking-wide text-ink-400">Selected resource</div>
              <div className="mt-1 flex flex-wrap items-center gap-2">
                <TypeBadge t={sel.resource_type} />
                {sel.units.length > 1 ? (
                  <Select value={unitIdx} onChange={(e) => setUnitIdx(Number(e.target.value))} className="py-0.5 text-xs" aria-label="Unit of joint deployment">
                    {sel.units.map((u, i) => <option key={u} value={i}>{u}</option>)}
                  </Select>
                ) : <span className="font-mono">{unit}</span>}
              </div>
              {sel.units.length > 1 && <div className="mt-1 text-[11px] text-ink-400">Joint deployment: {sel.units.join(" + ")}</div>}
              <div className="mt-1 text-xs text-ink-300">From {r?.base_name ?? "…"} ({r?.base})</div>
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-wide text-ink-400">Destination</div>
              <div className="mt-1 font-mono">{sel.incident}</div>
              {inc && <div className="mt-1 flex items-center gap-2 text-xs text-ink-300"><PriorityBadge p={inc.priority} /> {inc.location_label}</div>}
            </div>
            <div className="grid grid-cols-2 gap-3 rounded-lg border border-ink-700 bg-ink-850 p-3">
              <div><div className="text-[11px] uppercase text-ink-400">Est. arrival (incl. turnout)</div><div className="tabular text-lg font-semibold">{fmt.min(sel.travel_minutes)}</div></div>
              <div><div className="text-[11px] uppercase text-ink-400">Route distance</div><div className="tabular text-lg font-semibold">{r?.selected ? `${r.selected.km.toFixed(2)} km` : "—"}</div></div>
              <div><div className="text-[11px] uppercase text-ink-400">Driving time</div><div className="tabular">{r?.selected ? fmt.min(r.selected.minutes) : "—"}</div></div>
              <div><div className="text-[11px] uppercase text-ink-400">Road segments</div><div className="tabular">{r?.selected?.edges ?? "—"}</div></div>
            </div>
            <div>
              <div className="text-[11px] uppercase tracking-wide text-ink-400">Reason for selection</div>
              <p className="mt-1 text-xs text-ink-200">{sel.reason}</p>
              <p className="mt-1 text-[11px] text-ink-400">Chosen by the CSP solver from {sel.domain_size_after_ac3 ?? sel.domain_size_initial} feasible candidate value(s) after AC-3, subject to no-overlap, priority precedence and deadline constraints.</p>
            </div>
            <div className="flex flex-col gap-2 text-xs">
              <div className="text-[11px] uppercase tracking-wide text-ink-400">Routes</div>
              <RouteLine color={RTYPE_COLOR[sel.resource_type]} label="Selected (current conditions)" v={r?.selected} />
              <RouteLine color="#9fb0c8" dashed label="Alternate" v={r?.alternate} empty="No materially different alternate" />
              {r?.nominal_blocked
                ? <RouteLine color="#ef4444" dashed label={`Free-flow preferred – blocked (${r.blocked_edges_on_nominal} closed segment(s))`} v={r.nominal} />
                : <div className="text-ink-400">Preferred free-flow route is not blocked by any simulated closure.</div>}
            </div>
            <p className="text-[11px] text-ink-500">{r?.note}</p>
          </div>
        )}
      </aside>
    </div>
  );
}

function RouteLine({ color, label, v, dashed, empty }: { color: string; label: string; v: RouteResult["selected"] | undefined; dashed?: boolean; empty?: string }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="flex items-center gap-2">
        <span className="w-5 border-t-[3px]" style={{ borderColor: color, borderStyle: dashed ? "dashed" : "solid" }} />
        {label}
      </span>
      <span className="tabular text-ink-300">{v ? `${v.minutes.toFixed(1)} min · ${v.km.toFixed(1)} km` : empty ?? "—"}</span>
    </div>
  );
}
