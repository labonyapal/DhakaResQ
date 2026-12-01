import type { ReactNode } from "react";
import { Field, Input, Select, cx, td, th } from "../../components/ui";
import type { A3Meta, CondDict, GameParams, SearchStats } from "../../types/a3";
import { A3_COLOR, A3_LABEL, n2 } from "./a3model";

export function SourceBadge({ source }: { source: "live" | "precomputed" }) {
  const live = source === "live";
  return (
    <span className={cx("rounded-md border px-1.5 py-0.5 text-[10px] font-bold tracking-widest",
      live ? "border-emerald-400/50 bg-emerald-400/10 text-emerald-300" : "border-sky-400/50 bg-sky-400/10 text-sky-300")}
      title={live ? "Computed now by the backend for the parameters shown" : "Measured earlier by the benchmark generator and stored"}>
      {live ? "LIVE RESULT" : "PRECOMPUTED"}
    </span>
  );
}

export function AlgoDot({ alg }: { alg: keyof typeof A3_COLOR }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="h-2.5 w-2.5 rounded-sm" style={{ background: A3_COLOR[alg] }} />
      {A3_LABEL[alg]}
    </span>
  );
}

/** Graph / scenario / seed / branching controls shared by the game console and the search lab. */
export function GameFields({ meta, value, onChange, legDefault }: {
  meta?: A3Meta; value: GameParams; onChange: (v: GameParams) => void; legDefault?: number;
}) {
  const set = <K extends keyof GameParams>(k: K, v: GameParams[K]) => onChange({ ...value, [k]: v });
  const sc = meta?.scenarios.find((s) => s.key === value.scenario);
  return (
    <>
      <Field label="Road network" hint={value.graph === "full" ? "Full Dhaka OSM graph (49,721 vertices)" : "Benchmark SUBSET of the Dhaka graph – not the full network"}>
        <Select value={value.graph} onChange={(e) => onChange({ ...value, graph: e.target.value, source: null, target: null })}>
          {(meta?.graphs ?? [{ name: "full", nodes: 49721, edges: 64951 }]).map((g) => (
            <option key={g.name} value={g.name}>
              {g.name === "full" ? "Full Dhaka network" : g.name} · {g.nodes.toLocaleString()} nodes · {g.edges.toLocaleString()} edges
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Scenario" hint={sc?.description}>
        <Select value={value.scenario} onChange={(e) => set("scenario", e.target.value)}>
          {(meta?.scenarios ?? []).map((s) => <option key={s.key} value={s.key}>{s.letter}. {s.title}</option>)}
        </Select>
      </Field>
      <div className="grid grid-cols-3 gap-2">
        <Field label="Seed">
          <Input type="number" min={0} value={value.seed} onChange={(e) => set("seed", Number(e.target.value))} />
        </Field>
        <Field label="MAX options">
          <Input type="number" min={1} max={6} value={value.max_branch} onChange={(e) => set("max_branch", Number(e.target.value))} />
        </Field>
        <Field label="MIN budget">
          <Input type="number" min={0} max={12} value={value.disruption_budget} onChange={(e) => set("disruption_budget", Number(e.target.value))} />
        </Field>
      </div>
      <Field label="Leg length per MAX move (m)" hint={legDefault ? `Default for this network: ${legDefault} m` : undefined}>
        <Input type="number" min={100} max={3000} step={50} placeholder={legDefault ? String(legDefault) : "auto"}
          value={value.leg_m ?? ""} onChange={(e) => set("leg_m", e.target.value ? Number(e.target.value) : null)} />
      </Field>
    </>
  );
}

export function CondTable({ actual, reported }: { actual: CondDict; reported: CondDict }) {
  const rows: [keyof CondDict, string][] = [
    ["congestion", "Congestion (↑ worse)"], ["waterlogging", "Waterlogging (↑ worse)"],
    ["damage", "Road damage (↑ worse)"], ["safety", "Safety (↑ safer)"], ["blocked", "Blocked"],
  ];
  return (
    <table className="w-full text-xs">
      <thead><tr><th className={th}>Attribute</th><th className={th}>Actual</th><th className={th}>Reported</th></tr></thead>
      <tbody>
        {rows.map(([k, label]) => {
          const a = actual[k], r = reported[k];
          const diff = a !== r;
          return (
            <tr key={k} className="border-t border-ink-700/60">
              <td className={td}>{label}</td>
              <td className={cx(td, "tabular")}>{typeof a === "boolean" ? (a ? "yes" : "no") : a}</td>
              <td className={cx(td, "tabular", diff && "font-semibold text-fuchsia-300")}>
                {typeof r === "boolean" ? (r ? "yes" : "no") : r}{diff && " ⚠"}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export function StatsGrid({ stats, extra }: { stats: SearchStats; extra?: ReactNode }) {
  const items: [string, ReactNode][] = [
    ["Nodes visited", stats.nodes_visited.toLocaleString()],
    ["Nodes expanded", stats.nodes_expanded.toLocaleString()],
    ["Leaf evaluations", stats.terminal_evals.toLocaleString()],
    ["Max depth reached", `${stats.max_depth} / ${stats.depth_limit}`],
    ["Runtime", `${n2(stats.runtime_ms, 1)} ms`],
  ];
  if (stats.algorithm === "alphabeta") {
    items.push(["Branches pruned", stats.pruned_branches.toLocaleString()]);
    items.push(["Pruning %", stats.pruning_pct === null ? "—" : `${n2(stats.pruning_pct, 1)} %`]);
  }
  if (stats.algorithm === "mcts") {
    items.push(["Rollouts", stats.rollouts.toLocaleString()]);
    items.push(["Rollout steps", stats.rollout_steps.toLocaleString()]);
  }
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
      {items.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-2 border-b border-ink-800 py-1">
          <dt className="text-ink-400">{k}</dt><dd className="tabular text-ink-100">{v}</dd>
        </div>
      ))}
      {extra}
    </dl>
  );
}
