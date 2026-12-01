import { useEffect, useState } from "react";
import { useAction, useAsync } from "../hooks/useAsync";
import { useAllocationView } from "../hooks/useData";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { Category, Incident, Priority } from "../types/api";
import { CATEGORIES, CATEGORY_LABEL, PRIORITIES, PRIORITY_LABEL, RTYPE_COLOR, RTYPE_LABEL, STATUS_LABEL, fmt } from "../types/labels";
import DhakaMap from "../map/DhakaMap";
import IncidentDetailPanel from "../features/IncidentDetailPanel";
import NoScenario from "../features/NoScenario";
import { Button, Card, Empty, ErrorBanner, Field, Input, PriorityBadge, Select, Spinner, StatusBadge, cx, td, th } from "../components/ui";

export default function IncidentsPage() {
  const { scenarioId, version, touch } = useScenario();
  const [q, setQ] = useState("");
  const [qDebounced, setQDebounced] = useState("");
  const [priority, setPriority] = useState("");
  const [category, setCategory] = useState("");
  const [status, setStatus] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  useEffect(() => { const t = setTimeout(() => setQDebounced(q), 250); return () => clearTimeout(t); }, [q]);

  const list = useAsync(
    () => (scenarioId === null ? null : api.incidents(scenarioId, { q: qDebounced, priority, category, status })),
    [scenarioId, version, qDebounced, priority, category, status],
  );
  const { byInc } = useAllocationView();

  if (scenarioId === null) return <NoScenario />;
  const selected = list.data?.find((i) => i.id === selectedId) ?? null;

  return (
    <div className="flex h-full flex-col xl:flex-row">
      <div className="flex min-w-0 flex-1 flex-col gap-3 p-4 lg:p-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-xl font-semibold">Incident queue</h1>
            <p className="text-sm text-ink-400">Simulated incidents · ordered by report time on the simulation clock</p>
          </div>
          <Button variant="primary" onClick={() => setCreating(true)}>+ New incident</Button>
        </div>
        <div className="flex flex-wrap gap-2">
          <Input placeholder="Search code, road, notes…" value={q} onChange={(e) => setQ(e.target.value)} className="w-56" aria-label="Search incidents" />
          <Select value={priority} onChange={(e) => setPriority(e.target.value)} aria-label="Filter priority">
            <option value="">All priorities</option>
            {PRIORITIES.map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
          </Select>
          <Select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Filter category">
            <option value="">All categories</option>
            {CATEGORIES.map((c) => <option key={c} value={c}>{CATEGORY_LABEL[c]}</option>)}
          </Select>
          <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status">
            <option value="">All statuses</option>
            {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          {list.loading && <Spinner />}
          <span className="ml-auto self-center text-xs text-ink-400">{list.data?.length ?? 0} incidents</span>
        </div>
        <ErrorBanner error={list.error} />
        <div className="min-h-0 flex-1 overflow-auto rounded-xl border border-ink-700">
          <table className="w-full text-sm">
            <thead className="sticky top-0 z-10 bg-ink-900">
              <tr className="border-b border-ink-700">
                <th className={th}>Incident</th><th className={th}>Priority</th><th className={th}>Category</th>
                <th className={th}>Location</th><th className={th}>Received</th><th className={th}>Required</th>
                <th className={th}>Allocation</th>
              </tr>
            </thead>
            <tbody>
              {list.data?.map((inc) => {
                const alloc = byInc.get(inc.code);
                const rows = alloc?.rows;
                const filled = rows?.filter((r) => r.status === "assigned").length ?? 0;
                return (
                  <tr key={inc.id} onClick={() => setSelectedId(inc.id)}
                    className={cx("cursor-pointer border-b border-ink-800 hover:bg-ink-850", inc.id === selectedId && "bg-ink-800")}>
                    <td className={cx(td, "font-mono")}>{inc.code}</td>
                    <td className={td}><PriorityBadge p={inc.priority} /></td>
                    <td className={td}>{CATEGORY_LABEL[inc.category]} <span className="text-ink-400">S{inc.severity}</span></td>
                    <td className={cx(td, "max-w-[220px] truncate text-ink-300")} title={inc.location_label}>{inc.location_label}</td>
                    <td className={cx(td, "tabular text-ink-300")}>{fmt.simTime(inc.reported_minute)}</td>
                    <td className={td}>
                      <div className="flex flex-wrap gap-1">
                        {inc.requirements.map((r, i) => (
                          <span key={i} className="rounded px-1.5 py-0.5 text-[11px]" style={{ color: RTYPE_COLOR[r.type], background: `${RTYPE_COLOR[r.type]}1a` }}>
                            {r.count}×{RTYPE_LABEL[r.type].split(" ")[0]}{r.persons ? `(${r.persons}p)` : ""}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className={td}>
                      <div className="flex items-center gap-2">
                        <StatusBadge s={inc.status} />
                        {alloc && rows && (
                          <span className="tabular text-[11px] text-ink-400" title={alloc.source === "proposal" ? `Latest proposal (run #${alloc.runId}), not committed` : `Committed in run #${alloc.runId}`}>
                            {filled}/{rows.length} slots {alloc.source === "proposal" ? "proposed" : "committed"}
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {list.data?.length === 0 && <div className="p-6"><Empty title="No incidents match the filters" /></div>}
        </div>
      </div>
      <aside className="w-full shrink-0 overflow-auto border-l border-ink-700 bg-ink-900 p-4 xl:w-[440px]">
        {creating ? (
          <CreateIncident scenarioId={scenarioId} onDone={(inc) => { setCreating(false); if (inc) { setSelectedId(inc.id); touch(); } }} />
        ) : selected ? (
          <IncidentDetailPanel incident={selected} allocation={byInc.get(selected.code)}
            onChanged={touch} onClose={() => setSelectedId(null)} />
        ) : (
          <Empty title="No incident selected">Select a row to see requirements, deadline, candidate units, route feasibility and allocation.</Empty>
        )}
      </aside>
    </div>
  );
}

function CreateIncident({ scenarioId, onDone }: { scenarioId: number; onDone: (i?: Incident) => void }) {
  const [category, setCategory] = useState<Category>("medical");
  const [severity, setSeverity] = useState(2);
  const [priority, setPriority] = useState<Priority | "">("");
  const [point, setPoint] = useState<[number, number] | null>(null);
  const [minute, setMinute] = useState(0);
  const [notes, setNotes] = useState("");
  const create = useAction(async () => {
    if (!point) throw new Error("Click the map to set the incident location.");
    return api.createIncident(scenarioId, {
      category, severity, priority: priority || undefined, lat: point[0], lon: point[1],
      reported_minute: minute, notes,
    });
  });
  return (
    <Card title="New simulated incident">
      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Category">
            <Select value={category} onChange={(e) => setCategory(e.target.value as Category)}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{CATEGORY_LABEL[c]}</option>)}
            </Select>
          </Field>
          <Field label="Severity">
            <Select value={severity} onChange={(e) => setSeverity(Number(e.target.value))}>
              {[1, 2, 3].map((s) => <option key={s} value={s}>{s}</option>)}
            </Select>
          </Field>
          <Field label="Priority" hint="Blank = derived from profile">
            <Select value={priority} onChange={(e) => setPriority(e.target.value as Priority | "")}>
              <option value="">(profile default)</option>
              {PRIORITIES.map((p) => <option key={p} value={p}>{PRIORITY_LABEL[p]}</option>)}
            </Select>
          </Field>
          <Field label="Reported at (sim minute)">
            <Input type="number" min={0} max={1440} value={minute} onChange={(e) => setMinute(Number(e.target.value))} />
          </Field>
        </div>
        <Field label="Notes"><Input value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
        <div>
          <div className="mb-1 text-xs text-ink-300">Location — click the map {point && <span className="font-mono">({point[0].toFixed(5)}, {point[1].toFixed(5)})</span>}</div>
          <div className="h-64 overflow-hidden rounded-lg border border-ink-700">
            <DhakaMap onMapClick={(la, lo) => setPoint([la, lo])} pickedPoint={point} showRoadsDefault={false} />
          </div>
          <p className="mt-1 text-[11px] text-ink-500">Snapped server-side to the nearest vertex of the OSM routing graph. Requirements come from the editable incident profile.</p>
        </div>
        <ErrorBanner error={create.error} />
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={() => onDone()}>Cancel</Button>
          <Button variant="primary" busy={create.busy} onClick={async () => { const r = await create.run(); if (r) onDone(r); }}>Create incident</Button>
        </div>
      </div>
    </Card>
  );
}
