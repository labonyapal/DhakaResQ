import { Link } from "react-router-dom";
import { useAction, useAsync } from "../hooks/useAsync";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { AllocationProposal, CommittedState, RType } from "../types/api";
import {
  ALGO_LABEL, CATEGORY_LABEL, PRIORITIES, PRIORITY_COLOR, PRIORITY_LABEL, RTYPE_COLOR, RTYPE_LABEL, fmt,
} from "../types/labels";
import { Bar, Button, Card, Empty, ErrorBanner, Pill, Spinner, Stat } from "../components/ui";
import NoScenario from "../features/NoScenario";

const STATUS_ORDER = ["open", "allocated", "partial", "unallocated", "closed"];

export default function DashboardPage() {
  const { scenarioId, version, touch } = useScenario();
  const summary = useAsync(() => (scenarioId === null ? null : api.summary(scenarioId)), [scenarioId, version]);
  const meta = useAsync(() => api.networkMeta(), []);
  const commit = useAction(async (runId: number) => { await api.commit(runId); touch(); });

  if (scenarioId === null) return <NoScenario />;
  const s = summary.data;
  // Committed state (incident/resource tables) drives the status table and headline figures.
  // The latest proposal is shown separately and changes nothing until it is committed.
  const c = s?.committed;
  const avail = s ? Object.values(s.resources_by_type).reduce((a, t) => a + (t.available ?? 0), 0) : 0;

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4 p-4 lg:p-6">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold">Operations overview</h1>
          <p className="text-sm text-ink-400">{s?.scenario.name ?? "Loading…"} · all figures are simulated</p>
        </div>
        {summary.loading && <Spinner />}
      </div>
      <ErrorBanner error={summary.error} />
      {s && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Active incidents" value={c!.incidents_active} sub={`${c!.awaiting_allocation} awaiting allocation`} />
            <Stat label="Super-emergency" value={Object.values(s.incidents_by_priority.super_emergency ?? {}).reduce((a, b) => a + b, 0)}
              accent={PRIORITY_COLOR.super_emergency} sub="30-min window (configurable)" />
            <Stat label="Units available" value={`${avail} / ${s.resources_total}`} sub="across hospitals, fire stations, rescue bases" />
            <Stat label="Committed: fully allocated" value={`${c!.fully_allocated} / ${c!.incidents_active}`}
              accent={c!.run_ids.length ? "#22c55e" : undefined}
              sub={c!.run_ids.length ? `${c!.partially_allocated} partial · ${c!.slots_filled}/${c!.slots_total} slots filled` : "nothing committed yet"} />
          </div>

          <div className="grid gap-4 xl:grid-cols-3">
            <Card title="Incidents by priority & status (committed)" className="xl:col-span-2">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-[11px] uppercase tracking-wide text-ink-400">
                      <th className="py-1.5 text-left font-semibold">Priority</th>
                      {STATUS_ORDER.map((st) => <th key={st} className="px-2 text-right font-semibold">{st}</th>)}
                      <th className="px-2 text-right font-semibold">total</th>
                    </tr>
                  </thead>
                  <tbody className="tabular">
                    {PRIORITIES.map((p) => {
                      const row = s.incidents_by_priority[p] ?? {};
                      const total = Object.values(row).reduce((a, b) => a + b, 0);
                      return (
                        <tr key={p} className="border-t border-ink-800">
                          <td className="py-2"><span className="inline-flex items-center gap-2"><span className="h-2 w-2 rounded-full" style={{ background: PRIORITY_COLOR[p] }} />{PRIORITY_LABEL[p]}</span></td>
                          {STATUS_ORDER.map((st) => <td key={st} className="px-2 text-right text-ink-200">{row[st] ?? 0}</td>)}
                          <td className="px-2 text-right font-semibold">{total}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="mt-4 flex flex-wrap gap-2">
                {Object.entries(s.incidents_by_category).map(([c, n]) => (
                  <Pill key={c} color="#9fb0c8">{CATEGORY_LABEL[c as keyof typeof CATEGORY_LABEL] ?? c}: {n}</Pill>
                ))}
              </div>
            </Card>

            <Card title="Resources by type">
              <div className="flex flex-col gap-4">
                {(Object.keys(RTYPE_LABEL) as RType[]).map((t) => {
                  const st = s.resources_by_type[t] ?? {};
                  const total = Object.values(st).reduce((a, b) => a + b, 0);
                  return (
                    <div key={t}>
                      <div className="mb-1 flex justify-between text-sm">
                        <span style={{ color: RTYPE_COLOR[t] }}>{RTYPE_LABEL[t]}</span>
                        <span className="tabular text-ink-300">{st.available ?? 0} available / {total}</span>
                      </div>
                      <Bar value={st.available ?? 0} max={total} color={RTYPE_COLOR[t]} />
                      <div className="mt-1 text-[11px] text-ink-400">
                        {Object.entries(st).map(([k, v]) => `${k} ${v}`).join(" · ")}
                      </div>
                    </div>
                  );
                })}
              </div>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
            <CommittedCard c={c!} />
            <ProposalCard p={s.proposal} committing={commit.busy} error={commit.error}
              onCommit={(id) => void commit.run(id)} />
            <Card title="Recent events" bodyClass="p-0">
              <ul className="max-h-72 divide-y divide-ink-800 overflow-auto text-sm">
                {s.events.length === 0 && <li className="px-4 py-3 text-ink-400">No events.</li>}
                {s.events.map((e, i) => (
                  <li key={i} className="px-4 py-2">
                    <div className="flex items-center justify-between text-[11px] text-ink-400">
                      <span className="uppercase tracking-wide">{e.kind}</span>
                      <span>{new Date(e.ts).toLocaleTimeString()}</span>
                    </div>
                    <div className="text-ink-200">{e.message}</div>
                  </li>
                ))}
              </ul>
            </Card>
          </div>

          <Card title="Road network & data provenance">
            <div className="grid gap-3 text-sm md:grid-cols-4">
              <Kv k="OSM nodes in extract" v={fmt.n(meta.data?.raw_osm_nodes)} />
              <Kv k="Routing vertices / edges" v={meta.data ? `${fmt.n(meta.data.routing_vertices)} / ${fmt.n(meta.data.routing_edges)}` : "—"} />
              <Kv k="OSM snapshot" v={meta.data?.overpass_timestamp_osm_base?.slice(0, 10) ?? "—"} />
              <Kv k="Simulated road conditions" v={Object.entries(s.road_conditions).map(([k, v]) => `${v} ${k}`).join(", ") || "none"} />
            </div>
            <p className="mt-3 text-xs text-ink-400">
              Road geometry: © OpenStreetMap contributors (ODbL). Closures, waterlogging, congestion, incidents and unit
              counts are generated simulation data. OSM provides no live traffic or incident feeds.
            </p>
          </Card>
        </>
      )}
    </div>
  );
}

function Kv({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-ink-400">{k}</div>
      <div className="tabular text-ink-100">{v}</div>
    </div>
  );
}

export function CommittedCard({ c }: { c: CommittedState }) {
  const last = c.latest_run;
  return (
    <Card title="Committed allocation">
      <p className="mb-3 text-xs text-ink-400">Current incident and unit state. Only committing a proposal changes it.</p>
      <div className="grid grid-cols-2 gap-3 text-sm">
        <Kv k="Fully allocated" v={c.fully_allocated} />
        <Kv k="Partially allocated" v={c.partially_allocated} />
        <Kv k="Unallocated" v={c.unallocated} />
        <Kv k="Open (not yet allocated)" v={c.open} />
        <Kv k="Resource slots filled" v={c.slots_total ? `${c.slots_filled} / ${c.slots_total}` : "—"} />
        <Kv k="Units committed" v={c.units_committed} />
      </div>
      <div className="mt-3 text-xs text-ink-400">
        {last
          ? <>Last commit: run #{last.id} · {ALGO_LABEL[last.algorithm]}{c.run_ids.length > 1 && ` · ${c.run_ids.length} committed runs`}</>
          : "No allocation has been committed yet."}
      </div>
    </Card>
  );
}

export function ProposalCard({ p, onCommit, committing, error }: {
  p: AllocationProposal | null; onCommit: (runId: number) => void; committing: boolean; error: string | null;
}) {
  const run = p?.run;
  return (
    <Card title="Latest allocation proposal"
      actions={<Link to="/allocation" className="text-xs text-accent hover:underline">Open allocation →</Link>}>
      {!p || !run ? (
        <Empty title="No pending proposal">Run a solver on the Allocation page. Runs older than the last commit no longer apply.</Empty>
      ) : !run.metrics.solution_found ? (
        <Empty title={`Run #${run.id} found no assignment`}>{p.issues.join(" · ")}</Empty>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-400">
            <span className="text-sm text-ink-100">Run #{run.id} · {ALGO_LABEL[run.algorithm]}</span>
            {run.batch_id && <span className="font-mono">batch {run.batch_id}</span>}
            <Pill color={p.commit_ready ? "#f59e0b" : "#ef4444"}>{p.commit_ready ? "Proposal · not committed" : "Cannot commit as-is"}</Pill>
          </div>
          <div className="grid grid-cols-2 gap-3 text-sm">
            <Kv k="Fully allocated incidents" v={p.fully_allocated} />
            <Kv k="Partially allocated incidents" v={p.partially_allocated} />
            <Kv k="Unallocated incidents" v={p.unallocated} />
            <Kv k="Resource slots filled" v={`${p.slots_filled} / ${p.slots_total}`} />
            <Kv k="Hard-constraint violations" v={<span className={run.violations.length ? "text-rose-400" : "text-emerald-400"}>{run.violations.length}</span>} />
            <Kv k="Avg simulated travel" v={fmt.min(run.metrics.avg_travel_minutes)} />
          </div>
          <div className="flex flex-col gap-2">
            {PRIORITIES.map((pr) => {
              const m = run.metrics.priority[pr];
              return (
                <div key={pr}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span style={{ color: PRIORITY_COLOR[pr] }}>{PRIORITY_LABEL[pr]} served within window</span>
                    <span className="tabular text-ink-300">{m.fully_served_within_window} / {m.incidents}</span>
                  </div>
                  <Bar value={m.fully_served_within_window} max={m.incidents} color={PRIORITY_COLOR[pr]} />
                </div>
              );
            })}
          </div>
          {p.issues.length > 0 && (
            <ul className="text-xs text-rose-300">{p.issues.map((i) => <li key={i}>{i}. Re-run the solver.</li>)}</ul>
          )}
          <ErrorBanner error={error} />
          {p.commit_ready && (
            <div>
              <Button variant="primary" busy={committing} onClick={() => onCommit(run.id)}
                title="Re-validates server-side, then updates incident statuses and marks units assigned (simulated)">
                Commit proposal
              </Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
