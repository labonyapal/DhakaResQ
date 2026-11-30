import { useState } from "react";
import type { AC3Report } from "../../types/api";
import { RTYPE_LABEL, fmt } from "../../types/labels";
import { PriorityBadge, Stat, cx, td, th } from "../../components/ui";

export default function AC3ReportView({ r }: { r: AC3Report }) {
  const [onlyChanged, setOnlyChanged] = useState(true);
  const s = r.summary;
  const doms = (r.domains ?? []).filter((d) => !onlyChanged || d.before !== d.after || d.before === 0);
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
        <Stat label="Variables (slots)" value={s.variables} sub={r.problem ? `${r.problem.incidents} incidents · ${r.problem.units} units` : undefined} />
        <Stat label="Arcs (initial / processed)" value={`${fmt.n(s.arcs_initial)} / ${fmt.n(s.arcs_processed)}`} />
        <Stat label="Values removed" value={s.values_removed} sub={`${s.revisions} revisions · ${fmt.n(s.constraint_checks)} checks`} />
        <Stat label="Domain size (mean)" value={`${s.domain_mean_before} → ${s.domain_mean_after}`} sub={`total ${s.domain_total_before} → ${s.domain_total_after}`} />
        <Stat label="Wipeouts" value={`${s.ac3_wipeouts} AC-3 · ${s.unary_wipeouts} unary`} accent={s.ac3_wipeouts + s.unary_wipeouts ? "#f59e0b" : "#22c55e"} />
        <Stat label="AC-3 time" value={fmt.ms(s.time_ms)} sub={r.problem ? `routing ${fmt.ms(r.problem.routing_ms)} · build ${fmt.ms(r.problem.build_ms)}` : undefined} />
      </div>
      <div className={cx("rounded-lg border px-3 py-2 text-sm", s.consistent ? "border-emerald-500/30 bg-emerald-500/5 text-emerald-200" : "border-rose-500/40 bg-rose-500/10 text-rose-200")}>
        {s.consistent
          ? "Arc consistent: no total wipeout. UNASSIGNED (⊥) keeps the partial CSP consistent; real-domain wipeouts below are slots that provably cannot be served."
          : "Total domain wipeout: the CSP is inconsistent."}
      </div>

      {(r.wipeouts.length > 0 || r.unary_wipeouts.length > 0) && (
        <div className="grid gap-3 lg:grid-cols-2">
          <div>
            <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-400">AC-3 wipeouts (binary constraints)</h4>
            <ul className="max-h-52 overflow-auto rounded-lg border border-ink-700 text-xs">
              {r.wipeouts.length === 0 && <li className="px-3 py-2 text-ink-400">None.</li>}
              {r.wipeouts.map((w, i) => (
                <li key={i} className="border-b border-ink-800 px-3 py-1.5">
                  <span className="font-mono">{w.slot}</span> <span className="text-amber-300">{w.kind}</span> via arc to <span className="font-mono">{w.constraint_with}</span>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Unary wipeouts (no eligible unit at all)</h4>
            <ul className="max-h-52 overflow-auto rounded-lg border border-ink-700 text-xs">
              {r.unary_wipeouts.length === 0 && <li className="px-3 py-2 text-ink-400">None.</li>}
              {r.unary_wipeouts.map((w, i) => (
                <li key={i} className="border-b border-ink-800 px-3 py-1.5">
                  <span className="font-mono">{w.slot}</span>{" "}
                  <span className="text-ink-400">{Object.entries(w.eliminated ?? {}).map(([k, v]) => `${v} ${k}`).join(", ")}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {r.domains && (
        <div>
          <div className="mb-1 flex items-center justify-between">
            <h4 className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Domain sizes before / after AC-3</h4>
            <label className="flex items-center gap-1.5 text-xs text-ink-300">
              <input type="checkbox" checked={onlyChanged} onChange={(e) => setOnlyChanged(e.target.checked)} /> only changed or empty
            </label>
          </div>
          <div className="max-h-72 overflow-auto rounded-lg border border-ink-700">
            <table className="w-full text-xs">
              <thead className="sticky top-0 bg-ink-900"><tr className="border-b border-ink-700">
                <th className={th}>Slot</th><th className={th}>Type</th><th className={th}>Priority</th>
                <th className={th}>Before</th><th className={th}>After</th><th className={th}>Unary eliminations</th>
              </tr></thead>
              <tbody>
                {doms.slice(0, 400).map((d) => (
                  <tr key={d.slot} className="border-b border-ink-800">
                    <td className={cx(td, "font-mono")}>{d.slot}</td>
                    <td className={td}>{RTYPE_LABEL[d.type]}</td>
                    <td className={td}><PriorityBadge p={d.priority} /></td>
                    <td className={cx(td, "tabular")}>{d.before}</td>
                    <td className={cx(td, "tabular", d.after < d.before && "text-amber-300", d.after === 0 && "text-rose-400")}>{d.after}</td>
                    <td className={cx(td, "text-ink-400")}>{Object.entries(d.eliminated).map(([k, v]) => `${k} ${v}`).join(" · ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {doms.length === 0 && <div className="px-3 py-3 text-xs text-ink-400">No domain changed.</div>}
          </div>
        </div>
      )}

      {r.removal_log && r.removal_log.length > 0 && (
        <details className="rounded-lg border border-ink-700">
          <summary className="cursor-pointer px-3 py-2 text-xs text-ink-300">Propagation log ({r.removal_log.length} removals shown)</summary>
          <ul className="max-h-60 overflow-auto font-mono text-[11px] text-ink-300">
            {r.removal_log.map((l, i) => (
              <li key={i} className="border-t border-ink-800 px-3 py-1">
                revise({l.slot}, {l.arc_to}): removed {Array.isArray(l.value) ? l.value.join("+") : l.value} — {l.constraint}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
