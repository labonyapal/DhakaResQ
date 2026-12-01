import { useState } from "react";
import { Link } from "react-router-dom";
import { useAction, useAsync } from "../hooks/useAsync";
import type { IncidentAllocation } from "../hooks/useData";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { AssignmentRow, Incident } from "../types/api";
import { CATEGORY_LABEL, PRIORITY_COLOR, RTYPE_COLOR, RTYPE_LABEL, fmt } from "../types/labels";
import { Button, ErrorBanner, Pill, PriorityBadge, Spinner, StatusBadge, cx } from "../components/ui";

export default function IncidentDetailPanel({ incident, allocation, onChanged, onClose }: {
  incident: Incident;
  /** committed rows for committed incidents, latest-proposal rows for pending ones */
  allocation: IncidentAllocation | undefined;
  onChanged: () => void;
  onClose?: () => void;
}) {
  const { scenarioId, current } = useScenario();
  const [showCand, setShowCand] = useState(false);
  const cand = useAsync(
    () => (showCand && scenarioId !== null ? api.candidates(scenarioId, incident.id) : null),
    [showCand, scenarioId, incident.id],
  );
  const close = useAction(async () => { await api.closeIncident(incident.id); onChanged(); });
  const windows = current?.config.response_windows_minutes;
  const windowMin = windows?.[incident.priority];
  const assignments: AssignmentRow[] | undefined = allocation?.rows;
  const runId = allocation?.runId;

  return (
    <div className="flex flex-col gap-4 text-sm">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-base font-semibold">{incident.code}</span>
            <StatusBadge s={incident.status} />
          </div>
          <div className="mt-1 text-ink-300">{CATEGORY_LABEL[incident.category]} · severity {incident.severity}</div>
        </div>
        {onClose && <Button variant="ghost" onClick={onClose} aria-label="Close panel">✕</Button>}
      </div>

      <div className="grid grid-cols-2 gap-3 rounded-lg border border-ink-700 bg-ink-850 p-3">
        <div><div className="text-[11px] uppercase text-ink-400">Priority</div><PriorityBadge p={incident.priority} /></div>
        <div>
          <div className="text-[11px] uppercase text-ink-400">Urgency deadline</div>
          <div className="tabular" style={{ color: PRIORITY_COLOR[incident.priority] }}>
            {windowMin ? `${windowMin} min → by ${fmt.simTime(incident.reported_minute + windowMin)}` : "—"}
          </div>
        </div>
        <div><div className="text-[11px] uppercase text-ink-400">Reported</div><div className="tabular">{fmt.simTime(incident.reported_minute)} (sim clock)</div></div>
        <div><div className="text-[11px] uppercase text-ink-400">On-scene service</div><div className="tabular">{incident.service_minutes} min</div></div>
        <div className="col-span-2"><div className="text-[11px] uppercase text-ink-400">Location</div>
          <div>{incident.location_label} <span className="font-mono text-xs text-ink-400">({incident.lat.toFixed(5)}, {incident.lon.toFixed(5)})</span></div></div>
      </div>

      <section>
        <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Required resources</h3>
        <ul className="flex flex-col gap-1.5">
          {incident.requirements.map((r, i) => (
            <li key={i} className="flex flex-wrap items-center gap-2">
              <Pill color={RTYPE_COLOR[r.type]}>{r.count} × {RTYPE_LABEL[r.type]}</Pill>
              {r.persons ? <span className="text-xs text-ink-300">{r.persons} persons{r.allow_joint !== false ? " (joint 5+5 allowed)" : ""}</span> : null}
              {r.min_capacity && r.min_capacity > 1 ? <span className="text-xs text-ink-300">capacity ≥ {r.min_capacity}</span> : null}
              {(r.capabilities ?? []).map((c) => <span key={c} className="rounded bg-ink-800 px-1.5 py-0.5 font-mono text-[10px] text-ink-200">{c}</span>)}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">
          Allocation {allocation && (allocation.source === "proposal"
            ? `· proposal, not committed (run #${runId})`
            : `· committed (run #${runId})`)}
        </h3>
        {!assignments || assignments.length === 0 ? (
          <div className="text-ink-400">
            {incident.status === "closed" ? "Incident closed." : "No committed allocation, and the latest proposal does not cover it. Run a solver."}
          </div>
        ) : (
          <ul className="flex flex-col gap-2">
            {assignments.map((a) => (
              <li key={a.slot_id} className={cx("rounded-lg border p-2.5", a.status === "assigned" ? "border-emerald-500/30 bg-emerald-500/5" : "border-rose-500/30 bg-rose-500/5")}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs">{a.slot_id.split("/")[1]}</span>
                  {a.status === "assigned" ? (
                    <span className="font-mono text-xs text-emerald-300">{a.units.join(" + ")} · {fmt.min(a.travel_minutes)} · {a.distance_km?.toFixed(1)} km</span>
                  ) : (
                    <span className="text-xs font-semibold text-rose-300">UNMET</span>
                  )}
                </div>
                <div className="mt-1 text-xs text-ink-300">{a.reason}</div>
                <div className="mt-0.5 text-[11px] text-ink-500">domain {a.domain_size_initial} → {a.domain_size_after_ac3 ?? "—"} after AC-3</div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <div className="flex flex-wrap gap-2">
        <Button onClick={() => setShowCand((v) => !v)}>{showCand ? "Hide" : "Show"} candidates &amp; route feasibility</Button>
        {runId && assignments?.some((a) => a.status === "assigned") && (
          <Link to={`/dispatch?run=${runId}&incident=${incident.code}`}
            className="inline-flex items-center rounded-lg border border-ink-600 bg-ink-800 px-3 py-1.5 text-sm hover:bg-ink-700">
            View dispatch routes
          </Link>
        )}
        {incident.status !== "closed" && (
          <Button variant="danger" busy={close.busy} onClick={() => void close.run()}>Close incident</Button>
        )}
      </div>
      <ErrorBanner error={close.error ?? cand.error} />

      {showCand && (
        <section className="flex flex-col gap-3">
          {cand.loading && <div className="flex items-center gap-2 text-ink-400"><Spinner small /> Computing routes on the OSM graph…</div>}
          {cand.data?.slots.map((s) => (
            <div key={s.k} className="rounded-lg border border-ink-700">
              <div className="flex items-center justify-between border-b border-ink-700 px-3 py-1.5 text-xs">
                <span style={{ color: RTYPE_COLOR[s.type] }}>Slot {s.k + 1}: {RTYPE_LABEL[s.type]} {s.capabilities.join(", ")} {s.persons ? `· ${s.persons} persons` : ""}</span>
                <span className="text-ink-400">{s.feasible_count} feasible within {cand.data!.window_minutes} min</span>
              </div>
              <div className="max-h-48 overflow-auto">
                <table className="w-full text-xs">
                  <tbody>
                    {s.candidates.slice(0, 25).map((c) => (
                      <tr key={c.unit} className="border-t border-ink-800">
                        <td className="px-3 py-1 font-mono">{c.unit}</td>
                        <td className="px-2 py-1 text-ink-400">{c.state}</td>
                        <td className="tabular px-2 py-1 text-right">{c.travel_minutes !== null ? `${c.travel_minutes.toFixed(1)} min` : "no route"}</td>
                        <td className="px-3 py-1 text-right">
                          {c.feasible ? <span className="text-emerald-400">{c.joint_only ? "feasible (joint)" : "feasible"}</span>
                            : <span className="text-rose-300">{c.reason}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
