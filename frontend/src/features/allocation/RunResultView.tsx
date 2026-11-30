import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { RunDetail } from "../../types/api";
import { ALGO_LABEL, PRIORITIES, PRIORITY_COLOR, PRIORITY_LABEL, RTYPE_LABEL, fmt } from "../../types/labels";
import { Bar, Button, Input, Pill, PriorityBadge, Select, Stat, cx, td, th } from "../../components/ui";

const STAT_KEYS: [string, string][] = [
  ["nodes", "Nodes / assignments tried"], ["constraint_checks", "Constraint checks"], ["backtracks", "Backtracks"],
  ["backjumps", "Backjumps"], ["vars_skipped_by_jumps", "Variables skipped by jumps"], ["max_jump_distance", "Max jump distance"],
  ["fc_wipeouts", "Forward-check wipeouts"], ["bound_prunes", "Bound prunes (B&B)"], ["solutions", "Improving solutions"],
  ["iterations", "Iterations"], ["restarts", "Restarts"], ["best_conflict_score", "Best conflict score"],
  ["feasibility_rate", "Feasibility rate (restarts)"], ["repaired_slots", "Projection-repaired slots"],
  ["first_solution_ms", "First solution (ms)"], ["proved_optimal", "Proved optimal"], ["limit_reached", "Limit reached"],
];

export default function RunResultView({ run, onCommit, committing }: { run: RunDetail; onCommit?: () => void; committing?: boolean }) {
  const [filter, setFilter] = useState<"all" | "assigned" | "unassigned">("all");
  const [q, setQ] = useState("");
  const m = run.metrics;
  const rows = useMemo(() => run.assignments.filter((a) =>
    (filter === "all" || a.status === filter) && (!q || a.slot_id.toLowerCase().includes(q.toLowerCase()) || a.units.join(" ").toLowerCase().includes(q.toLowerCase())),
  ), [run.assignments, filter, q]);

  if (!m.solution_found) {
    return <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">
      No complete assignment was produced within the limits ({String(run.solver_stats.skipped ?? "search limit reached")}). Nothing is reported as dispatched.
    </div>;
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold">Run #{run.id} · {ALGO_LABEL[run.algorithm]}</span>
        <Pill color={run.feasible ? "#22c55e" : "#ef4444"}>{run.feasible ? "Validated: 0 hard-constraint violations" : `${run.violations.length} violations – not dispatchable`}</Pill>
        {run.committed && <Pill color="#60a5fa">Committed</Pill>}
        <span className="text-xs text-ink-400">seed {run.seed} · {String(run.solver_stats.variant ?? "")}</span>
        <div className="ml-auto flex gap-2">
          <Link to={`/dispatch?run=${run.id}`} className="rounded-lg border border-ink-600 bg-ink-800 px-3 py-1.5 text-sm hover:bg-ink-700">Dispatch routes</Link>
          {onCommit && !run.committed && run.feasible && (
            <Button variant="primary" busy={committing} onClick={onCommit} title="Re-validates server-side, then marks units assigned (simulated)">Commit allocation</Button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Incidents fully served" value={`${m.incidents_fully_served}/${m.incidents_total}`} sub={`${m.incidents_fully_served_pct}% · ${m.incidents_partial} partial · ${m.incidents_unserved} unserved`} />
        <Stat label="Slots filled" value={`${m.slots_filled}/${m.slots_total}`} sub={`${m.slots_filled_pct}% · ${m.slots_unmet} unmet`} />
        <Stat label="Avg travel (sim.)" value={fmt.min(m.avg_travel_minutes)} sub={`${fmt.n(m.total_route_km, 1)} km total`} />
        <Stat label="Modelled cost" value={fmt.n(m.total_cost, 0)} sub={run.params.budget ? `budget ${run.params.budget}` : "no budget cap"} />
        <Stat label="Utilisation" value={`${m.utilization_pct}%`} sub={`${m.units_used} of ${m.units_available} available units`} />
        <Stat label="Time" value={fmt.ms(run.timings.solver_ms)} sub={`AC-3 ${fmt.ms(run.timings.ac3_ms)} · total ${fmt.ms(run.timings.total_ms)}`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="flex flex-col gap-3 rounded-lg border border-ink-700 p-3">
          <h4 className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Priority success (within window)</h4>
          {PRIORITIES.map((p) => (
            <div key={p}>
              <div className="mb-1 flex justify-between text-xs">
                <span style={{ color: PRIORITY_COLOR[p] }}>{PRIORITY_LABEL[p]}</span>
                <span className="tabular text-ink-300">{m.priority[p].fully_served_within_window}/{m.priority[p].incidents} incidents · {m.priority[p].slots_filled}/{m.priority[p].slots} slots</span>
              </div>
              <Bar value={m.priority[p].fully_served_within_window} max={m.priority[p].incidents} color={PRIORITY_COLOR[p]} />
            </div>
          ))}
          <div className="mt-1 text-[11px] text-ink-400">Unmet weight (lexicographic objective): <span className="tabular">{fmt.n(m.unmet_weight)}</span></div>
        </div>
        <div className="rounded-lg border border-ink-700 p-3">
          <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Search statistics</h4>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
            {STAT_KEYS.filter(([k]) => run.solver_stats[k] !== undefined && run.solver_stats[k] !== null).map(([k, label]) => (
              <div key={k} className="contents">
                <dt className="text-ink-400">{label}</dt>
                <dd className="tabular text-right">{typeof run.solver_stats[k] === "number" ? fmt.n(run.solver_stats[k] as number, k === "feasibility_rate" ? 2 : 0) : String(run.solver_stats[k])}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="rounded-lg border border-ink-700 p-3">
          <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Unmet demand by reason</h4>
          {Object.keys(m.unmet_reason_counts).length === 0 ? <div className="text-xs text-emerald-300">All slots filled.</div> : (
            <ul className="flex flex-col gap-1.5 text-xs">
              {Object.entries(m.unmet_reason_counts).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                <li key={k} className="flex justify-between gap-2"><span className="text-ink-300">{k}</span><span className="tabular">{v}</span></li>
              ))}
            </ul>
          )}
          {run.violations.length > 0 && (
            <ul className="mt-2 text-xs text-rose-300">{run.violations.slice(0, 8).map((v, i) => <li key={i}>{v.constraint}: {v.slot} – {v.detail}</li>)}</ul>
          )}
        </div>
      </div>

      <div>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h4 className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Slot assignments</h4>
          <Select value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)} className="py-1 text-xs" aria-label="Filter assignments">
            <option value="all">All ({run.assignments.length})</option>
            <option value="assigned">Assigned ({m.slots_filled})</option>
            <option value="unassigned">Unassigned ({m.slots_unmet})</option>
          </Select>
          <Input placeholder="Filter slot / unit" value={q} onChange={(e) => setQ(e.target.value)} className="py-1 text-xs" />
        </div>
        <div className="max-h-[28rem] overflow-auto rounded-lg border border-ink-700">
          <table className="w-full text-xs">
            <thead className="sticky top-0 bg-ink-900"><tr className="border-b border-ink-700">
              <th className={th}>Slot</th><th className={th}>Priority</th><th className={th}>Type</th><th className={th}>Unit(s)</th>
              <th className={th}>Travel</th><th className={th}>Domain</th><th className={th}>Reason / explanation</th>
            </tr></thead>
            <tbody>
              {rows.slice(0, 600).map((a) => (
                <tr key={a.slot_id} className={cx("border-b border-ink-800", a.status === "unassigned" && "bg-rose-500/5")}>
                  <td className={cx(td, "font-mono")}>{a.slot_id}</td>
                  <td className={td}><PriorityBadge p={a.priority} /></td>
                  <td className={td}>{RTYPE_LABEL[a.resource_type]}</td>
                  <td className={cx(td, "font-mono")}>{a.units.length ? a.units.join(" + ") : <span className="text-rose-300">UNASSIGNED</span>}</td>
                  <td className={cx(td, "tabular")}>{a.travel_minutes !== null ? `${a.travel_minutes.toFixed(1)} min` : "—"}</td>
                  <td className={cx(td, "tabular text-ink-400")}>{a.domain_size_initial}→{a.domain_size_after_ac3 ?? "—"}</td>
                  <td className={cx(td, "text-ink-300")}>{a.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <div className="text-[11px] text-ink-500">
        Environment: Python {String(run.environment?.python)} · {String(run.environment?.platform)} · {String(run.environment?.cpu_count)} CPUs ·
        limits: {run.params.time_limit_s}s / {fmt.n(run.params.node_limit as number)} nodes / {fmt.n(run.params.max_iterations as number)} MC iterations
      </div>
    </div>
  );
}
