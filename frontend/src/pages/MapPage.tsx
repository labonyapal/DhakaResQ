import { useMemo, useState } from "react";
import { useAction, useAsync } from "../hooks/useAsync";
import { useAllocationView, useBases } from "../hooks/useData";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { Incident } from "../types/api";
import { RTYPE_COLOR } from "../types/labels";
import DhakaMap, { MapLegend, type DispatchLink } from "../map/DhakaMap";
import IncidentDetailPanel from "../features/IncidentDetailPanel";
import NoScenario from "../features/NoScenario";
import { Card, ErrorBanner, SimBadge, Spinner } from "../components/ui";

export default function MapPage() {
  const { scenarioId, version, touch } = useScenario();
  const incidents = useAsync(() => (scenarioId === null ? null : api.incidents(scenarioId)), [scenarioId, version]);
  const resources = useAsync(() => (scenarioId === null ? null : api.resources(scenarioId)), [scenarioId, version]);
  const conditions = useAsync(() => (scenarioId === null ? null : api.conditions(scenarioId)), [scenarioId, version]);
  const bases = useBases();
  const { byInc, committed } = useAllocationView();
  const committedRows = useMemo(() => Object.values(committed).flat(), [committed]);
  const [selected, setSelected] = useState<Incident | null>(null);
  const toggle = useAction(async (id: number, active: boolean) => { await api.toggleCondition(id, active); touch(); });

  const baseUnits = useMemo(() => {
    const m: Record<string, number> = {};
    resources.data?.forEach((r) => { m[r.base_id] = (m[r.base_id] ?? 0) + 1; });
    return m;
  }, [resources.data]);

  const links = useMemo<DispatchLink[]>(() => {
    if (!committedRows.length || !resources.data || !bases.data || !incidents.data) return [];
    const unitBase = new Map(resources.data.map((r) => [r.code, r.base_id]));
    const baseLoc = new Map(bases.data.map((b) => [b.id, [b.lat, b.lon] as [number, number]]));
    const incLoc = new Map(incidents.data.map((i) => [i.code, [i.lat, i.lon] as [number, number]]));
    const out: DispatchLink[] = [];
    committedRows.forEach((a) => a.units.forEach((u) => {
      const from = baseLoc.get(unitBase.get(u) ?? "");
      const to = incLoc.get(a.incident);
      if (from && to) out.push({ from, to, color: RTYPE_COLOR[a.resource_type], label: `${u} → ${a.incident} (${a.travel_minutes?.toFixed(1)} min by road)` });
    }));
    return out;
  }, [committedRows, resources.data, bases.data, incidents.data]);

  if (scenarioId === null) return <NoScenario />;
  const sel = selected ? incidents.data?.find((i) => i.id === selected.id) ?? selected : null;
  const condList = (conditions.data?.zones ?? []);

  return (
    <div className="flex h-full min-h-[600px] flex-col lg:flex-row">
      <div className="relative min-h-[420px] flex-1">
        <DhakaMap
          incidents={incidents.data}
          bases={bases.data}
          baseUnits={baseUnits}
          conditions={conditions.data}
          links={links}
          selectedIncident={sel?.code}
          onIncidentClick={setSelected}
        />
        <div className="pointer-events-none absolute left-14 top-3 z-[500] flex items-center gap-2 rounded-lg border border-ink-700 bg-ink-900/90 px-3 py-1.5 text-xs">
          <SimBadge /> Simulated incidents &amp; road conditions on the OSM Dhaka network
          {(incidents.loading || conditions.loading) && <Spinner small />}
        </div>
        <div className="absolute inset-x-3 bottom-6 z-[500] rounded-lg border border-ink-700 bg-ink-900/90 px-3 py-2">
          <MapLegend />
          {links.length > 0 && <div className="mt-1 text-[11px] text-ink-400">Dotted links: committed dispatches (straight lines for overview; exact road routes on the Dispatch page). Uncommitted proposals are not drawn.</div>}
        </div>
      </div>
      <aside className="w-full shrink-0 overflow-auto border-l border-ink-700 bg-ink-900 p-4 lg:w-[420px]">
        <ErrorBanner error={incidents.error ?? conditions.error ?? toggle.error} />
        {sel ? (
          <IncidentDetailPanel
            incident={sel}
            allocation={byInc.get(sel.code)}
            onChanged={() => { touch(); }}
            onClose={() => setSelected(null)}
          />
        ) : (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-ink-300">Select an incident marker to inspect its requirements, deadline, candidates and assigned units.</p>
            <Card title={`Road conditions (${condList.length} zones · ${conditions.data?.edges.features.length ?? 0} segments)`} bodyClass="p-0">
              <ul className="max-h-[50vh] divide-y divide-ink-800 overflow-auto text-xs">
                {conditions.data && conditions.data.global_congestion_factor !== 1 && (
                  <li className="px-3 py-2 text-ink-300">Citywide congestion ×{conditions.data.global_congestion_factor.toFixed(2)} on all edges</li>
                )}
                {Array.from(new Map(conditions.data?.edges.features.map((f) => [f.properties.condition_id, f.properties]) ?? []).values())
                  .map((p) => (
                    <li key={String(p.condition_id)} className="flex items-center justify-between gap-2 px-3 py-2">
                      <span className={p.kind === "closure" ? "text-rose-300" : "text-sky-300"}>{String(p.label)}</span>
                      <button
                        className="shrink-0 rounded border border-ink-600 px-2 py-0.5 text-[11px] hover:bg-ink-800"
                        onClick={() => void toggle.run(Number(p.condition_id), !(p.active !== false))}
                      >{p.active !== false ? "Clear" : "Re-apply"}</button>
                    </li>
                  ))}
              </ul>
            </Card>
            <p className="text-[11px] text-ink-500">Clearing or re-applying a condition changes the edge costs used by routing and the CSP domains in the next AC-3/solver run.</p>
          </div>
        )}
      </aside>
    </div>
  );
}
