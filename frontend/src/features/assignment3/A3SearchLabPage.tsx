import { useCallback, useState } from "react";
import { A3BarChart, A3LineChart } from "../../charts/A3Charts";
import { Button, Card, ErrorBanner, Field, Input, SimBadge, cx, td, th } from "../../components/ui";
import { useAction, useAsync } from "../../hooks/useAsync";
import AdversarialMap from "../../map/AdversarialMap";
import { a3api } from "../../services/a3api";
import type { A3Algorithm, DecisionParams, DecisionResult } from "../../types/a3";
import { A3_COLOR, A3_LABEL, KIND_LABEL, n2 } from "./a3model";
import { AlgoDot, GameFields, SourceBadge } from "./parts";
import { SearchTreeCard } from "./SearchTreeView";

const ALL_ALGS: A3Algorithm[] = ["minimax", "alphabeta", "mcts"];

const DEFAULTS: DecisionParams = {
  graph: "full", scenario: "combined", seed: 1, source: null, target: null, leg_m: null, max_branch: 3,
  disruption_budget: 4, depth: 4, algorithms: ["minimax", "alphabeta", "mcts"], mcts_budgets: [50, 100, 200], mcts_seeds: [1, 2, 3],
};

const parseList = (s: string) => s.split(/[,\s]+/).map(Number).filter((n) => Number.isFinite(n) && n > 0);

export default function A3SearchLabPage() {
  const meta = useAsync(() => a3api.meta(), []);
  const [p, setP] = useState<DecisionParams>(DEFAULTS);
  const [budgets, setBudgets] = useState("50, 100, 200");
  const [seeds, setSeeds] = useState("1, 2, 3");
  const [res, setRes] = useState<DecisionResult | null>(null);
  const fn = useCallback(() => a3api.decision({ ...p, mcts_budgets: parseList(budgets), mcts_seeds: parseList(seeds) }), [p, budgets, seeds]);
  const run = useAction(fn);

  return (
    <div className="flex flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold">Search lab – one decision, three algorithms</h1>
        <SimBadge />
        <span className="text-xs text-ink-400">Same game tree, depth, action order and evaluation function for every algorithm; caches cleared before each run.</span>
      </header>
      <div className="grid gap-4 xl:grid-cols-[20rem_minmax(0,1fr)]">
        <Card title="Configuration" bodyClass="flex flex-col gap-3">
          <GameFields meta={meta.data} value={p} onChange={(v) => setP({ ...p, ...v })} />
          <Field label="Algorithms to run" hint="Run one algorithm or all three on the same decision">
            <div className="flex flex-wrap gap-3 pt-1">
              {ALL_ALGS.map((a) => (
                <label key={a} className="flex cursor-pointer items-center gap-1.5 text-sm text-ink-100">
                  <input type="checkbox" id={`alg-${a}`} checked={p.algorithms.includes(a)} className="accent-sky-400"
                    onChange={(e) => setP({ ...p, algorithms: e.target.checked ? ALL_ALGS.filter((x) => x === a || p.algorithms.includes(x)) : p.algorithms.filter((x) => x !== a) })} />
                  <AlgoDot alg={a} />
                </label>
              ))}
            </div>
          </Field>
          <Field label="Search depth (plies, MAX+MIN)" hint="Identical for Minimax, Alpha-Beta and MCTS">
            <Input type="number" min={1} max={8} value={p.depth} onChange={(e) => setP({ ...p, depth: Number(e.target.value) })} />
          </Field>
          <Field label="MCTS rollout budgets" hint="e.g. 50, 100, 200, 400">
            <Input value={budgets} disabled={!p.algorithms.includes("mcts")} onChange={(e) => setBudgets(e.target.value)} />
          </Field>
          <Field label="MCTS seeds (repeated runs)" hint="Fixed seeds → reproducible; several seeds → variability. The search tree is shown for the first seed.">
            <Input value={seeds} disabled={!p.algorithms.includes("mcts")} onChange={(e) => setSeeds(e.target.value)} />
          </Field>
          <Button variant="primary" busy={run.busy} disabled={!p.algorithms.length}
            onClick={async () => { const r = await run.run(); if (r) setRes(r); }}>
            {p.algorithms.length === 1 ? `Run ${A3_LABEL[p.algorithms[0]]}` : p.algorithms.length ? "Run comparison" : "Select an algorithm"}
          </Button>
          <p className="text-[11px] text-ink-500">The search tree card replays each algorithm's real game tree step by step. Depth 2–3 gives a fully labelled tree.</p>
          <p className="text-[11px] text-ink-500">On the full network a depth-5 Minimax can take tens of seconds; every number shown is measured, never estimated.</p>
          <ErrorBanner error={run.error ?? meta.error} />
        </Card>
        {res ? <Results r={res} /> : (
          <Card><p className="text-sm text-ink-400">Run a comparison to see nodes visited / expanded / pruned, runtimes, the selected actions and how MCTS changes with its rollout budget.</p></Card>
        )}
      </div>
      {res && <SearchTreeCard key={res.run_id} r={res} />}
    </div>
  );
}

function Results({ r }: { r: DecisionResult }) {
  const mm = r.results.minimax, ab = r.results.alphabeta;
  const algs = (["minimax", "alphabeta"] as const).filter((a) => r.results[a]);
  const metric = (label: string, f: (s: NonNullable<typeof mm>) => string) => (
    <tr key={label} className="border-t border-ink-700/60">
      <td className={td}>{label}</td>
      {algs.map((a) => <td key={a} className={cx(td, "tabular")}>{f(r.results[a]!)}</td>)}
    </tr>
  );
  const budgetsData = r.mcts_summary.map((s) => ({
    budget: s.budget, value: s.value_mean, value_sd: s.value_sd,
    stability: s.stability * 100, agree: s.agrees_with_minimax === null ? null : s.agrees_with_minimax * 100,
    runtime: s.runtime_ms_mean, expanded: s.nodes_expanded_mean,
  }));
  const seed1 = r.mcts.filter((m) => m.seed === r.mcts[0]?.seed);
  const rootKeys = Array.from(new Set(seed1.flatMap((m) => m.root.map((x) => x.action))));

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {algs.length > 0 && <Card title={<span className="flex items-center gap-2">{algs.length === 2 ? "Minimax vs Alpha-Beta" : A3_LABEL[algs[0]]} <SourceBadge source="live" /></span>}
        actions={<span className="text-xs text-ink-400">run #{r.run_id} · {r.graph.name} ({r.graph.nodes.toLocaleString()} nodes) · {r.scenario.letter}. {r.scenario.title} · depth {r.depth}</span>}>
        {r.checks && (
          <div className="mb-3 flex flex-wrap gap-2 text-xs">
            <Check ok={r.checks.same_value} label="Same minimax value" />
            <Check ok={r.checks.same_action} label="Same selected action" />
            <span className="rounded-md bg-ink-800 px-2 py-1 text-ink-200">Alpha-Beta visits <b>{n2(r.checks.node_reduction_pct, 1)} %</b> fewer nodes</span>
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr><th className={th}>Metric</th>{algs.map((a) => <th key={a} className={th}><AlgoDot alg={a} /></th>)}</tr></thead>
            <tbody>
              {metric("Selected action", (x) => x.kind ? `${KIND_LABEL[x.kind] ?? x.kind} (${x.action?.split(":").pop()})` : "—")}
              {metric("Evaluated utility", (x) => n2(x.value, 3))}
              {metric("Nodes visited", (x) => x.stats.nodes_visited.toLocaleString())}
              {metric("Nodes expanded", (x) => x.stats.nodes_expanded.toLocaleString())}
              {metric("Leaf evaluations", (x) => x.stats.terminal_evals.toLocaleString())}
              {metric("Branches pruned", (x) => x.stats.algorithm === "alphabeta" ? x.stats.pruned_branches.toLocaleString() : "0 (no pruning)")}
              {metric("Pruning % of branches", (x) => x.stats.pruning_pct === null ? "—" : `${n2(x.stats.pruning_pct, 1)} %`)}
              {metric("Max depth reached", (x) => String(x.stats.max_depth))}
              {metric("Runtime", (x) => `${n2(x.stats.runtime_ms, 1)} ms`)}
              {metric("Completed", (x) => x.completed ? "yes" : `no – ${x.note}`)}
            </tbody>
          </table>
        </div>
        {mm && ab && (
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            <A3BarChart title="Nodes visited" data={[{ m: "visited", minimax: mm.stats.nodes_visited, alphabeta: ab.stats.nodes_visited }]} x="m"
              series={[{ key: "minimax", label: "Minimax", color: A3_COLOR.minimax }, { key: "alphabeta", label: "Alpha-Beta", color: A3_COLOR.alphabeta }]} />
            <A3BarChart title="Nodes expanded" data={[{ m: "expanded", minimax: mm.stats.nodes_expanded, alphabeta: ab.stats.nodes_expanded }]} x="m"
              series={[{ key: "minimax", label: "Minimax", color: A3_COLOR.minimax }, { key: "alphabeta", label: "Alpha-Beta", color: A3_COLOR.alphabeta }]} />
            <A3BarChart title="Runtime" unit="ms" data={[{ m: "runtime", minimax: mm.stats.runtime_ms, alphabeta: ab.stats.runtime_ms }]} x="m"
              series={[{ key: "minimax", label: "Minimax", color: A3_COLOR.minimax }, { key: "alphabeta", label: "Alpha-Beta", color: A3_COLOR.alphabeta }]} />
          </div>
        )}
      </Card>}

      {r.mcts_summary.length > 0 && (
        <Card title={<span className="flex items-center gap-2">MCTS – rollout budgets <SourceBadge source="live" /></span>}>
          <div className="grid gap-3 lg:grid-cols-2">
            <A3LineChart title="Estimated value vs rollouts" subtitle="mean ± sd over seeds" data={budgetsData} x="budget" xLabel="rollouts"
              series={[{ key: "value", label: "MCTS estimated utility", color: A3_COLOR.mcts }]}
              reference={mm?.value != null ? { y: mm.value, label: `minimax value ${n2(mm.value)}` } : undefined} />
            <A3LineChart title="Decision stability & agreement with Minimax" subtitle="% of seeds" data={budgetsData} x="budget" xLabel="rollouts" digits={0} yDomain={[0, 100]}
              series={[{ key: "stability", label: "same action across seeds", color: A3_COLOR.mcts },
                { key: "agree", label: "matches Minimax action", color: A3_COLOR.minimax, dash: "5 4" }]} />
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr>{["Rollouts", "Runs", "Modal action", "Stability", "= Minimax", "Est. value (mean ± sd)", "Nodes expanded", "Nodes visited", "Runtime (mean)"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
              <tbody>{r.mcts_summary.map((s) => (
                <tr key={s.budget} className="border-t border-ink-700/60">
                  <td className={cx(td, "tabular")}>{s.budget}</td><td className={cx(td, "tabular")}>{s.runs}</td>
                  <td className={td}>{s.modal_action.split(":").slice(1).join(" ")}</td>
                  <td className={cx(td, "tabular")}>{n2(s.stability * 100, 0)} %</td>
                  <td className={cx(td, "tabular")}>{s.agrees_with_minimax === null ? "—" : `${n2(s.agrees_with_minimax * 100, 0)} %`}</td>
                  <td className={cx(td, "tabular")}>{n2(s.value_mean, 3)} ± {n2(s.value_sd, 3)}</td>
                  <td className={cx(td, "tabular")}>{n2(s.nodes_expanded_mean, 0)}</td>
                  <td className={cx(td, "tabular")}>{n2(s.nodes_visited_mean, 0)}</td>
                  <td className={cx(td, "tabular")}>{n2(s.runtime_ms_mean, 0)} ms</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <div className="mt-3 overflow-x-auto">
            <div className="mb-1 text-[11px] uppercase tracking-wide text-ink-400">Root action visit counts (seed {r.mcts[0]?.seed})</div>
            <table className="w-full text-xs">
              <thead><tr><th className={th}>Root action</th>{seed1.map((m) => <th key={m.budget} className={th}>{m.budget} rollouts</th>)}</tr></thead>
              <tbody>{rootKeys.map((k) => (
                <tr key={k} className="border-t border-ink-700/60">
                  <td className={td}>{k.split(":").slice(1).join(" ")}</td>
                  {seed1.map((m) => {
                    const row = m.root.find((x) => x.action === k);
                    return <td key={m.budget} className={cx(td, "tabular", m.action === k && "font-semibold text-emerald-300")}>{row?.visits ?? 0}{m.action === k && " ✓"}</td>;
                  })}
                </tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}

      <Card title="Root options on the map">
        <div className="h-72 overflow-hidden rounded-lg border border-ink-700">
          <AdversarialMap layer="actual" source={r.source_latlon} target={r.target_latlon}
            plan={mm?.route_coords ?? ab?.route_coords ?? r.mcts[0]?.route_coords ?? null}
            alternatives={r.root_options.filter((o) => o.action !== (mm?.action ?? ab?.action ?? r.mcts[0]?.action)).map((o) => o.coords)}
            fitKey={`${r.run_id}`} />
        </div>
        <ul className="mt-2 text-xs text-ink-300">
          {r.root_options.map((o) => (
            <li key={o.action}>{KIND_LABEL[o.kind] ?? o.kind} · {o.action.split(":").pop()} · reported route cost {n2(o.estimated_cost)}{o.action === mm?.action ? ` · chosen by ${A3_LABEL.minimax} & ${A3_LABEL.alphabeta}` : ""}</li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

function Check({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span className={cx("rounded-md px-2 py-1 font-medium", ok ? "bg-emerald-400/10 text-emerald-300" : "bg-rose-500/15 text-rose-300")}>
      {ok ? "✓" : "✗"} {label}
    </span>
  );
}
