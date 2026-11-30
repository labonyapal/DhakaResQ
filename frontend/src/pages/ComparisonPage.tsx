import { useEffect, useMemo, useState } from "react";
import { useAction, useAsync } from "../hooks/useAsync";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { AggStat, Algorithm, CompareResult } from "../types/api";
import { ALGORITHMS, ALGO_COLOR, ALGO_LABEL, fmt } from "../types/labels";
import MetricChart, { toData } from "../features/comparison/MetricChart";
import NoScenario from "../features/NoScenario";
import { Button, Card, Empty, ErrorBanner, Field, Input, Select, Spinner, cx, td, th } from "../components/ui";

const ROWS: { key: string; label: string; digits?: number; unit?: string }[] = [
  { key: "solver_ms", label: "Solver time", unit: "ms", digits: 1 },
  { key: "ac3_ms", label: "AC-3 time (shared)", unit: "ms", digits: 1 },
  { key: "total_ms", label: "End-to-end time", unit: "ms", digits: 1 },
  { key: "nodes", label: "Nodes / iterations" },
  { key: "constraint_checks", label: "Constraint checks" },
  { key: "backtracks", label: "Backtracks" },
  { key: "backjumps", label: "Backjumps (CBJ)" },
  { key: "restarts", label: "Restarts (MC)" },
  { key: "best_conflict_score", label: "Best conflict score (MC)" },
  { key: "feasibility_rate", label: "Feasibility rate (MC)", digits: 2 },
  { key: "incidents_fully_served", label: "Incidents fully served", digits: 1 },
  { key: "incidents_fully_served_pct", label: "Fully served %", digits: 1 },
  { key: "served_super_emergency", label: "Super-emergency served", digits: 1 },
  { key: "served_emergency", label: "Emergency served", digits: 1 },
  { key: "slots_filled_pct", label: "Slots filled %", digits: 1 },
  { key: "slots_unmet", label: "Unmet slots", digits: 1 },
  { key: "unmet_weight", label: "Unmet weight (objective)" },
  { key: "avg_travel_minutes", label: "Avg travel (min)", digits: 2 },
  { key: "total_route_km", label: "Total route km", digits: 1 },
  { key: "total_cost", label: "Modelled cost" },
  { key: "utilization_pct", label: "Utilisation %", digits: 1 },
];

export default function ComparisonPage() {
  const { scenarioId, version, touch } = useScenario();
  const [seeds, setSeeds] = useState("1,2,3");
  const [timeLimit, setTimeLimit] = useState(10);
  const [nodeLimit, setNodeLimit] = useState(200000);
  const [iters, setIters] = useState(20000);
  const [result, setResult] = useState<CompareResult | null>(null);
  const [batch, setBatch] = useState("");

  const runs = useAsync(() => (scenarioId === null ? null : api.runs(scenarioId, undefined, 500)), [scenarioId, version]);
  const batches = useMemo(() => Array.from(new Set((runs.data ?? []).map((r) => r.batch_id).filter(Boolean))) as string[], [runs.data]);
  useEffect(() => { setResult(null); setBatch(""); }, [scenarioId]);

  const compare = useAction(async () => {
    if (scenarioId === null) return;
    const s = seeds.split(/[,\s]+/).filter(Boolean).map(Number);
    if (!s.length || s.some(Number.isNaN)) throw new Error("Seeds must be a comma-separated list of integers.");
    const r = await api.compare(scenarioId, { seeds: s, time_limit_s: timeLimit, node_limit: nodeLimit, max_iterations: iters });
    setResult(r);
    setBatch(r.batch_id);
    touch();
  });
  const loadBatch = useAction(async (b: string) => { setBatch(b); setResult(b ? await api.batch(b) : null); });

  if (scenarioId === null) return <NoScenario />;
  const agg = result?.aggregate;
  const algs = ALGORITHMS.filter((a) => agg?.[a]) as Algorithm[];
  const cell = (a: Algorithm, key: string, digits = 0) => {
    const s = agg?.[a]?.[key] as AggStat | undefined;
    if (!s) return "—";
    return `${fmt.n(s.mean, digits)}${s.std ? ` ± ${fmt.n(s.std, digits)}` : ""}`;
  };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4 p-4 lg:p-6">
      <div>
        <h1 className="text-xl font-semibold">Algorithm comparison</h1>
        <p className="text-sm text-ink-400">Same scenario, same routing table, same AC-3 domains, same constraints and limits for every algorithm. All values are measured from real runs stored in the database.</p>
      </div>
      <Card title="Experiment">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Seeds (one run per algorithm per seed)"><Input value={seeds} onChange={(e) => setSeeds(e.target.value)} className="w-44" /></Field>
          <Field label="Time limit (s)"><Input type="number" className="w-24" value={timeLimit} onChange={(e) => setTimeLimit(Number(e.target.value))} /></Field>
          <Field label="Node limit"><Input type="number" className="w-32" value={nodeLimit} onChange={(e) => setNodeLimit(Number(e.target.value))} /></Field>
          <Field label="MC iterations"><Input type="number" className="w-28" value={iters} onChange={(e) => setIters(Number(e.target.value))} /></Field>
          <Button variant="primary" busy={compare.busy} onClick={() => void compare.run()}>Run comparison</Button>
          <div className="ml-auto">
            <Field label="Or open a previous batch">
              <Select value={batch} onChange={(e) => void loadBatch.run(e.target.value)} className="min-w-48">
                <option value="">— select batch —</option>
                {batches.map((b) => <option key={b} value={b}>{b}</option>)}
              </Select>
            </Field>
          </div>
        </div>
        {compare.busy && <div className="mt-3 flex items-center gap-2 text-sm text-ink-400"><Spinner small /> Running {3 * (seeds.split(",").filter(Boolean).length)} solver runs (up to {timeLimit}s each)…</div>}
        <div className="mt-3"><ErrorBanner error={compare.error ?? loadBatch.error} /></div>
      </Card>

      {!agg ? <Empty title="No comparison loaded">Run a comparison or open a previous batch. BT and CBJ are deterministic; repeated seeds measure timing variance. Min-Conflicts varies by seed.</Empty> : (
        <>
          <div className="flex flex-wrap gap-4 text-xs text-ink-300">
            {algs.map((a) => (
              <span key={a} className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm" style={{ background: ALGO_COLOR[a] }} />
                {ALGO_LABEL[a]} · {String(agg[a].runs)} runs · {String(agg[a].feasible_runs)} validated · {String(agg[a].violations_total)} violations
              </span>
            ))}
            <span className="text-ink-500">batch {result?.batch_id}</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <MetricChart title="Solver runtime" unit="ms" data={toData(agg, "solver_ms", algs)} />
            <MetricChart title="Search effort (nodes / MC iterations)" data={toData(agg, "nodes", algs)} digits={0} />
            <MetricChart title="Constraint checks" data={toData(agg, "constraint_checks", algs)} digits={0} />
            <MetricChart title="Incidents fully served" unit="%" data={toData(agg, "incidents_fully_served_pct", algs)} />
            <MetricChart title="Resource slots filled" unit="%" data={toData(agg, "slots_filled_pct", algs)} />
            <MetricChart title="Unmet slots" data={toData(agg, "slots_unmet", algs)} />
            <MetricChart title="Super-emergency incidents served" data={toData(agg, "served_super_emergency", algs)} />
            <MetricChart title="Average simulated travel" unit="min" data={toData(agg, "avg_travel_minutes", algs)} digits={2} />
          </div>
          <Card title="Side-by-side metrics (table view)" bodyClass="p-0">
            <div className="overflow-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b border-ink-700">
                  <th className={th}>Metric</th>
                  {algs.map((a) => <th key={a} className={th}><span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-sm" style={{ background: ALGO_COLOR[a] }} />{ALGO_LABEL[a]}</span></th>)}
                </tr></thead>
                <tbody>
                  {ROWS.map((r) => (
                    <tr key={r.key} className="border-b border-ink-800">
                      <td className={cx(td, "text-ink-300")}>{r.label}</td>
                      {algs.map((a) => <td key={a} className={cx(td, "tabular")}>{cell(a, r.key, r.digits ?? 0)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
          <Card title="Individual runs" bodyClass="p-0">
            <div className="max-h-72 overflow-auto">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-ink-900"><tr className="border-b border-ink-700">
                  <th className={th}>Run</th><th className={th}>Algorithm</th><th className={th}>Seed</th><th className={th}>Solver time</th>
                  <th className={th}>Nodes/iter.</th><th className={th}>Served</th><th className={th}>Unmet slots</th><th className={th}>Unmet weight</th><th className={th}>Valid</th>
                </tr></thead>
                <tbody>
                  {result?.runs.map((r) => (
                    <tr key={r.id} className="border-b border-ink-800">
                      <td className={cx(td, "font-mono")}>#{r.id}</td><td className={td}>{ALGO_LABEL[r.algorithm]}</td>
                      <td className={cx(td, "tabular")}>{r.seed}</td><td className={cx(td, "tabular")}>{fmt.ms(r.timings.solver_ms)}</td>
                      <td className={cx(td, "tabular")}>{fmt.n(r.solver_stats.nodes as number)}</td>
                      <td className={cx(td, "tabular")}>{r.metrics.incidents_fully_served}/{r.metrics.incidents_total}</td>
                      <td className={cx(td, "tabular")}>{r.metrics.slots_unmet}</td>
                      <td className={cx(td, "tabular")}>{fmt.n(r.metrics.unmet_weight)}</td>
                      <td className={td}>{r.feasible ? "✓ 0 violations" : `✗ ${r.violations.length}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
