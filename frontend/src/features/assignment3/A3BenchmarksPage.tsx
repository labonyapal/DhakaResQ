import { useMemo, useState } from "react";
import { A3BarChart, A3LineChart } from "../../charts/A3Charts";
import { Card, Empty, ErrorBanner, Field, Select, SimBadge, Spinner, cx, td, th } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { a3api } from "../../services/a3api";
import type { Benchmarks } from "../../types/a3";
import { A3_ALGOS, A3_COLOR, A3_LABEL, n2 } from "./a3model";
import { AlgoDot, SourceBadge } from "./parts";

export default function A3BenchmarksPage() {
  const bench = useAsync(() => a3api.benchmarks(), []);
  const runs = useAsync(() => a3api.runs(), []);
  return (
    <div className="flex flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold">Benchmarks & experiment results</h1>
        <SimBadge />
      </header>
      {bench.loading && <Spinner />}
      {bench.error && (
        <Empty title="No precomputed benchmarks found">
          {bench.error} Generate them on the backend with <code className="font-mono">python -m app.experiments.benchmark</code>.
        </Empty>
      )}
      {bench.data && <Precomputed b={bench.data} />}
      <Card title={<span className="flex items-center gap-2">Recent live runs <SourceBadge source="live" /></span>} bodyClass="p-0 max-h-72 overflow-auto">
        <ErrorBanner error={runs.error} />
        <table className="w-full text-xs">
          <thead className="sticky top-0 bg-ink-900"><tr>{["#", "When", "Kind", "Network", "Scenario", "Algorithm", "Seed", "Summary"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
          <tbody>{(runs.data ?? []).map((r) => (
            <tr key={r.id} className="border-t border-ink-700/60">
              <td className={cx(td, "tabular")}>{r.id}</td>
              <td className={td}>{new Date(r.created_at).toLocaleString()}</td>
              <td className={td}>{r.kind}</td><td className={td}>{r.graph}</td><td className={td}>{r.scenario}</td>
              <td className={td}>{r.algorithm}</td><td className={cx(td, "tabular")}>{r.seed}</td>
              <td className={cx(td, "text-ink-400")}>
                {r.kind === "episode"
                  ? `actual ${n2(r.summary.actual_cost as number)} · est. ${n2(r.summary.estimated_cost as number)} · Δ vs baseline ${n2(r.summary.cost_increase_pct as number, 1)} %`
                  : r.kind === "integrated"
                    ? `integrated · ${String(r.summary.incident ?? "")} · ${String(r.summary.allocation ?? "")} · ${String(r.summary.emergency_status ?? "")}`
                    : `same value: ${String((r.summary.checks as { same_value?: boolean } | null)?.same_value ?? "—")}`}
              </td>
            </tr>
          ))}</tbody>
        </table>
      </Card>
    </div>
  );
}

function Precomputed({ b }: { b: Benchmarks }) {
  const depths = b.config.depths;
  const [depth, setDepth] = useState<number>(depths.includes(4) ? 4 : depths[depths.length - 1]);
  const graphsByName = b.graphs.map((g) => g.name);
  const searchGraphs = Array.from(new Set(b.aggregates.search.map((r) => r.graph)));
  const [mg, setMg] = useState<string>(searchGraphs.includes("full") ? "full" : searchGraphs[0]);
  const scGraphs = Array.from(new Set(b.aggregates.scenarios.map((r) => r.graph)));
  const [sg, setSg] = useState<string>(scGraphs[scGraphs.length - 1]);
  const budgets = b.config.mcts_budgets;
  const [budget, setBudget] = useState<number>(budgets.includes(200) ? 200 : budgets[budgets.length - 1]);

  const sizeData = useMemo(() => searchGraphs.map((g) => {
    const mm = b.aggregates.search.find((r) => r.graph === g && r.depth === depth && r.algorithm === "minimax");
    const ab = b.aggregates.search.find((r) => r.graph === g && r.depth === depth && r.algorithm === "alphabeta");
    const mc = b.aggregates.mcts.find((r) => r.graph === g && r.budget === budget);
    return {
      graph: g, nodes: mm?.nodes ?? ab?.nodes ?? 0,
      minimax: mm?.nodes_visited_mean ?? null, alphabeta: ab?.nodes_visited_mean ?? null,
      minimax_rt: mm?.runtime_ms_mean ?? null, alphabeta_rt: ab?.runtime_ms_mean ?? null, mcts_rt: mc?.runtime_ms_mean ?? null,
      reduction: ab?.node_reduction_pct_mean ?? null,
    };
  }).sort((x, y) => x.nodes - y.nodes), [b, depth, budget, searchGraphs]);

  const depthData = depths.map((d) => {
    const mm = b.aggregates.search.find((r) => r.graph === mg && r.depth === d && r.algorithm === "minimax");
    const ab = b.aggregates.search.find((r) => r.graph === mg && r.depth === d && r.algorithm === "alphabeta");
    return { depth: `depth ${d}`, minimax: mm?.nodes_visited_mean ?? null, alphabeta: ab?.nodes_visited_mean ?? null, reduction: ab?.node_reduction_pct_mean ?? null, pruning: ab?.pruning_pct_mean ?? null };
  });
  const mctsRows = b.aggregates.mcts.filter((r) => r.graph === mg);
  const mmRef = b.aggregates.search.find((r) => r.graph === mg && r.algorithm === "minimax" && r.depth === Number(b.config.mcts_depth));
  const mctsData = mctsRows.map((r) => ({
    budget: r.budget, value: r.estimated_value_mean, value_sd: r.estimated_value_sd, regret: r.regret_mean,
    optimal: r.optimal_action_rate === null ? null : r.optimal_action_rate * 100,
    stability: r.decision_stability === null ? null : r.decision_stability * 100, runtime: r.runtime_ms_mean, runtime_sd: r.runtime_ms_sd,
  }));
  const scen = b.aggregates.scenarios.filter((r) => r.graph === sg);
  const scenKeys = Array.from(new Set(scen.map((r) => `${r.letter}`))).sort();
  const scenData = scenKeys.map((L) => {
    const row: Record<string, number | string | null> = { s: L };
    for (const a of A3_ALGOS) row[a] = scen.find((r) => r.letter === L && r.algorithm === a)?.cost_increase_pct_mean ?? null;
    return row;
  });
  const gapData = scenKeys.map((L) => {
    const row: Record<string, number | string | null> = { s: L };
    for (const a of A3_ALGOS) row[a] = scen.find((r) => r.letter === L && r.algorithm === a)?.estimation_gap_mean ?? null;
    return row;
  });
  const algSeries = A3_ALGOS.map((a) => ({ key: a, label: A3_LABEL[a], color: A3_COLOR[a] }));

  return (
    <>
      <Card title={<span className="flex items-center gap-2">Benchmark run <SourceBadge source="precomputed" /></span>}>
        <p className="text-sm text-ink-300">
          Generated <b>{new Date(b.generated_at).toLocaleString()}</b> in {n2(b.total_seconds, 0)} s · Python {b.environment.python} · {b.environment.note}.
          Condition seeds {b.config.condition_seeds.join(", ")}, MCTS seeds {b.config.mcts_seeds.join(", ")}, episode seeds {b.config.episode_seeds.join(", ")}.
        </p>
        <p className="mt-1 text-xs text-ink-400">{b.notice}</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr>{["Graph", "Vertices", "Road segments", "Directed arcs", "Type"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
            <tbody>{b.graphs.map((g) => (
              <tr key={g.name} className="border-t border-ink-700/60">
                <td className={td}>{g.name}</td><td className={cx(td, "tabular")}>{g.nodes.toLocaleString()}</td>
                <td className={cx(td, "tabular")}>{g.edges.toLocaleString()}</td><td className={cx(td, "tabular")}>{g.arcs.toLocaleString()}</td>
                <td className={td}>{g.is_full_network ? <b className="text-emerald-300">Full Dhaka OSM network</b> : "Subset for benchmarking"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Card>

      <Card title="Performance against network size" actions={
        <div className="flex gap-2">
          <Field label=""><Select value={depth} onChange={(e) => setDepth(Number(e.target.value))}>{depths.map((d) => <option key={d} value={d}>depth {d}</option>)}</Select></Field>
          <Field label=""><Select value={budget} onChange={(e) => setBudget(Number(e.target.value))}>{budgets.map((x) => <option key={x} value={x}>MCTS {x} rollouts</option>)}</Select></Field>
        </div>}>
        <div className="grid gap-3 lg:grid-cols-2">
          <A3LineChart title={`Nodes visited vs network size (depth ${depth})`} subtitle="log–log · mean over seeds" data={sizeData} x="nodes" xLabel="graph vertices" logX logY digits={0}
            series={[{ key: "minimax", label: "Minimax", color: A3_COLOR.minimax }, { key: "alphabeta", label: "Alpha-Beta", color: A3_COLOR.alphabeta }]} />
          <A3LineChart title="Decision runtime vs network size" subtitle={`log–log · ms · depth ${depth}, MCTS ${budget} rollouts`} data={sizeData} x="nodes" xLabel="graph vertices" logX logY digits={1}
            series={[{ key: "minimax_rt", label: "Minimax", color: A3_COLOR.minimax }, { key: "alphabeta_rt", label: "Alpha-Beta", color: A3_COLOR.alphabeta }, { key: "mcts_rt", label: "MCTS", color: A3_COLOR.mcts }]} />
        </div>
        <p className="mt-2 text-xs text-ink-400">The game tree&apos;s size depends on the branching at the decision points, not directly on the graph size; the graph size drives the cost of each node (the A* cost-to-go searches).</p>
      </Card>

      <Card title="Minimax vs Alpha-Beta by depth" actions={<Select value={mg} onChange={(e) => setMg(e.target.value)}>{searchGraphs.map((g) => <option key={g} value={g}>{g}</option>)}</Select>}>
        <div className="grid gap-3 lg:grid-cols-2">
          <A3BarChart title={`Nodes visited · ${mg}`} subtitle="mean over condition seeds" data={depthData} x="depth"
            series={[{ key: "minimax", label: "Minimax", color: A3_COLOR.minimax }, { key: "alphabeta", label: "Alpha-Beta", color: A3_COLOR.alphabeta }]} />
          <A3BarChart title={`Alpha-Beta node reduction vs Minimax · ${mg}`} unit="%" digits={1} data={depthData} x="depth"
            series={[{ key: "reduction", label: "nodes not visited (%)", color: A3_COLOR.alphabeta }]} />
        </div>
        <SearchTable b={b} graph={mg} />
      </Card>

      <Card title={`MCTS rollout budgets · ${mg}`}>
        <div className="grid gap-3 lg:grid-cols-3">
          <A3LineChart title="Estimated value vs rollouts" subtitle="mean ± sd" data={mctsData} x="budget" xLabel="rollouts"
            series={[{ key: "value", label: "MCTS estimate", color: A3_COLOR.mcts }]}
            reference={mmRef?.value_mean != null ? { y: mmRef.value_mean, label: "minimax value" } : undefined} />
          <A3LineChart title="Decision quality vs rollouts" subtitle="% of runs" data={mctsData} x="budget" xLabel="rollouts" digits={0} yDomain={[0, 100]}
            series={[{ key: "optimal", label: "minimax-optimal action", color: A3_COLOR.mcts }, { key: "stability", label: "stable across seeds", color: A3_COLOR.minimax, dash: "5 4" }]} />
          <A3LineChart title="Runtime vs rollouts" subtitle="ms · mean ± sd" data={mctsData} x="budget" xLabel="rollouts" digits={1}
            series={[{ key: "runtime", label: "MCTS runtime", color: A3_COLOR.mcts }]} />
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr>{["Rollouts", "Runs", "Est. value", "Regret vs minimax", "Optimal action", "Stability", "Nodes expanded", "Nodes visited", "Runtime"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
            <tbody>{mctsRows.map((r) => (
              <tr key={r.budget} className="border-t border-ink-700/60">
                <td className={cx(td, "tabular")}>{r.budget}</td><td className={cx(td, "tabular")}>{r.runs}</td>
                <td className={cx(td, "tabular")}>{n2(r.estimated_value_mean, 3)} ± {n2(r.estimated_value_sd, 3)}</td>
                <td className={cx(td, "tabular")}>{n2(r.regret_mean, 3)}</td>
                <td className={cx(td, "tabular")}>{r.optimal_action_rate === null ? "—" : `${n2(r.optimal_action_rate * 100, 0)} %`}</td>
                <td className={cx(td, "tabular")}>{r.decision_stability === null ? "—" : `${n2(r.decision_stability * 100, 0)} %`}</td>
                <td className={cx(td, "tabular")}>{n2(r.nodes_expanded_mean, 0)}</td><td className={cx(td, "tabular")}>{n2(r.nodes_visited_mean, 0)}</td>
                <td className={cx(td, "tabular")}>{n2(r.runtime_ms_mean, 0)} ms</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Card>

      <Card title="Performance under different disruption scenarios" actions={<Select value={sg} onChange={(e) => setSg(e.target.value)}>{scGraphs.map((g) => <option key={g} value={g}>{g}</option>)}</Select>}>
        <div className="grid gap-3 lg:grid-cols-2">
          <A3BarChart title="Actual route cost increase vs no-disruption baseline" subtitle="% · mean over seeds" unit="%" digits={1} data={scenData} x="s" series={algSeries} />
          <A3BarChart title="Estimation gap (actual − estimated cost)" subtitle="> 0 = coordinator under-estimated (misled)" digits={2} data={gapData} x="s" series={algSeries} />
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-xs">
            <thead><tr>{["Scenario", "Algorithm", "Reached", "Actual cost", "Baseline", "Δ %", "Estimated", "Gap", "Reroutes", "Disruptions", "Misreported driven", "Nodes visited", "Search ms"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
            <tbody>{scen.map((r) => (
              <tr key={r.scenario + r.algorithm} className="border-t border-ink-700/60">
                <td className={td}>{r.letter}. {r.scenario}</td><td className={td}><AlgoDot alg={r.algorithm} /></td>
                <td className={cx(td, "tabular")}>{n2((r.reached_rate ?? 0) * 100, 0)} %</td>
                <td className={cx(td, "tabular")}>{n2(r.actual_cost_mean)}</td><td className={cx(td, "tabular")}>{n2(r.baseline_actual_cost_mean)}</td>
                <td className={cx(td, "tabular")}>{n2(r.cost_increase_pct_mean, 1)}</td><td className={cx(td, "tabular")}>{n2(r.estimated_cost_mean)}</td>
                <td className={cx(td, "tabular")}>{n2(r.estimation_gap_mean)}</td><td className={cx(td, "tabular")}>{n2(r.reroutes_mean, 1)}</td>
                <td className={cx(td, "tabular")}>{n2(r.disruptions_mean, 1)}</td><td className={cx(td, "tabular")}>{n2(r.misreported_driven_mean, 1)}</td>
                <td className={cx(td, "tabular")}>{n2(r.nodes_visited_mean, 0)}</td><td className={cx(td, "tabular")}>{n2(r.search_runtime_ms_mean, 0)}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        <p className="mt-2 text-xs text-ink-400">Scenario letters: {graphsByName.length ? "A normal · B heavy traffic · C waterlogging · D blockage · E false congestion · F false waterlogging · G false safety · H combined · I no disruption" : ""}.</p>
      </Card>
    </>
  );
}

function SearchTable({ b, graph }: { b: Benchmarks; graph: string }) {
  const rows = b.aggregates.search.filter((r) => r.graph === graph);
  return (
    <div className="mt-3 overflow-x-auto">
      <table className="w-full text-xs">
        <thead><tr>{["Depth", "Algorithm", "Completed", "Nodes visited", "Expanded", "Leaf evals", "Pruned branches", "Pruning %", "Node reduction %", "Runtime ms", "Value", "= Minimax"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((r) => (
          <tr key={`${r.depth}${r.algorithm}`} className="border-t border-ink-700/60">
            <td className={cx(td, "tabular")}>{r.depth}</td><td className={td}><AlgoDot alg={r.algorithm} /></td>
            <td className={cx(td, "tabular")}>{r.completed}/{r.runs}</td>
            <td className={cx(td, "tabular")}>{n2(r.nodes_visited_mean, 0)}</td><td className={cx(td, "tabular")}>{n2(r.nodes_expanded_mean, 0)}</td>
            <td className={cx(td, "tabular")}>{n2(r.terminal_evals_mean, 0)}</td><td className={cx(td, "tabular")}>{n2(r.pruned_branches_mean, 0)}</td>
            <td className={cx(td, "tabular")}>{n2(r.pruning_pct_mean, 1)}</td><td className={cx(td, "tabular")}>{n2(r.node_reduction_pct_mean, 1)}</td>
            <td className={cx(td, "tabular")}>{n2(r.runtime_ms_mean, 1)}</td><td className={cx(td, "tabular")}>{n2(r.value_mean, 3)}</td>
            <td className={td}>{r.all_same_value === null ? "" : r.all_same_value ? "✓ same" : "✗"}</td>
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}
