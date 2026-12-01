import { useMemo, useState } from "react";
import { useAction, useAsync } from "../hooks/useAsync";
import { useBases } from "../hooks/useData";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { RType, ResourceState } from "../types/api";
import { RESOURCE_STATES, RTYPE_COLOR, RTYPE_LABEL, STATE_LABEL } from "../types/labels";
import NoScenario from "../features/NoScenario";
import { ErrorBanner, Select, Spinner, Stat, StateBadge, TypeBadge, cx, td, th } from "../components/ui";

export default function ResourcesPage() {
  const { scenarioId, version, touch } = useScenario();
  const [rtype, setRtype] = useState("");
  const [state, setState] = useState("");
  const [base, setBase] = useState("");
  const all = useAsync(() => (scenarioId === null ? null : api.resources(scenarioId)), [scenarioId, version]);
  const bases = useBases();
  const update = useAction(async (rid: number, s: ResourceState) => { await api.updateResource(rid, { state: s }); all.reload(); touch(); });
  const baseName = useMemo(() => new Map(bases.data?.map((b) => [b.id, b]) ?? []), [bases.data]);

  if (scenarioId === null) return <NoScenario />;
  const rows = (all.data ?? []).filter((r) => (!rtype || r.rtype === rtype) && (!state || r.state === state) && (!base || r.base_id === base));
  const counts = (t: RType) => {
    const xs = all.data?.filter((r) => r.rtype === t) ?? [];
    return { total: xs.length, avail: xs.filter((r) => r.state === "available").length };
  };
  const usedBases = Array.from(new Set(all.data?.map((r) => r.base_id) ?? [])).sort();

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4 p-4 lg:p-6">
      <div>
        <h1 className="text-xl font-semibold">Resource inventory</h1>
        <p className="text-sm text-ink-400">Base locations from OpenStreetMap (rescue bases simulated); unit counts, capabilities and states are simulated.</p>
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {(Object.keys(RTYPE_LABEL) as RType[]).map((t) => {
          const c = counts(t);
          return <Stat key={t} label={RTYPE_LABEL[t]} value={`${c.avail} / ${c.total}`} sub="available / total" accent={RTYPE_COLOR[t]} />;
        })}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Select value={rtype} onChange={(e) => setRtype(e.target.value)} aria-label="Filter type">
          <option value="">All types</option>
          {(Object.keys(RTYPE_LABEL) as RType[]).map((t) => <option key={t} value={t}>{RTYPE_LABEL[t]}</option>)}
        </Select>
        <Select value={state} onChange={(e) => setState(e.target.value)} aria-label="Filter state">
          <option value="">All states</option>
          {RESOURCE_STATES.map((s) => <option key={s} value={s}>{STATE_LABEL[s]}</option>)}
        </Select>
        <Select value={base} onChange={(e) => setBase(e.target.value)} aria-label="Filter base" className="max-w-xs">
          <option value="">All bases</option>
          {usedBases.map((b) => <option key={b} value={b}>{b} · {baseName.get(b)?.name ?? ""}</option>)}
        </Select>
        {(all.loading || update.busy) && <Spinner />}
        <span className="ml-auto text-xs text-ink-400">{rows.length} units</span>
      </div>
      <ErrorBanner error={all.error ?? update.error} />
      <div className="overflow-auto rounded-xl border border-ink-700">
        <table className="w-full text-sm">
          <thead className="bg-ink-900">
            <tr className="border-b border-ink-700">
              <th className={th}>Unit</th><th className={th}>Type</th><th className={th}>Base / hospital / station</th>
              <th className={th}>Capabilities</th><th className={th}>Capacity</th><th className={th}>Cost model</th><th className={th}>State</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const b = baseName.get(r.base_id);
              return (
                <tr key={r.id} className="border-b border-ink-800">
                  <td className={cx(td, "font-mono")}>{r.code}</td>
                  <td className={td}><TypeBadge t={r.rtype} /></td>
                  <td className={td}>
                    <div>{b?.name ?? r.base_id}</div>
                    <div className="text-[11px] text-ink-400">{r.base_id} · {b?.source === "OSM" ? "OSM location" : "simulated location"}</div>
                  </td>
                  <td className={td}>
                    <div className="flex flex-wrap gap-1">
                      {r.capabilities.map((c) => <span key={c} className="rounded bg-ink-800 px-1.5 py-0.5 font-mono text-[10px]">{c}</span>)}
                    </div>
                  </td>
                  <td className={cx(td, "tabular")}>
                    {r.rtype === "rescue" ? `${r.team_size}-person team` : r.rtype === "ambulance" ? `${r.capacity} patient${r.capacity > 1 ? "s" : ""}` : "—"}
                  </td>
                  <td className={cx(td, "tabular text-ink-300")}>{r.cost_base} + {r.cost_per_km}/km</td>
                  <td className={td}>
                    <div className="flex items-center gap-2">
                      <StateBadge s={r.state} />
                      {r.assigned_incidents.length > 0 && (
                        <span className="font-mono text-[11px] text-ink-300" title="Committed assignment">→ {r.assigned_incidents.join(", ")}</span>
                      )}
                      <Select aria-label={`Set state of ${r.code}`} className="py-0.5 text-xs" value={r.state}
                        onChange={(e) => void update.run(r.id, e.target.value as ResourceState)}>
                        {RESOURCE_STATES.map((s) => <option key={s} value={s}>{STATE_LABEL[s]}</option>)}
                      </Select>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-ink-500">Only units in state “available” enter CSP domains (availability constraint). Changing a state here affects the next AC-3 / solver run.</p>
    </div>
  );
}
