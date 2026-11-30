import { useEffect, useState } from "react";
import { useAction, useAsync } from "../hooks/useAsync";
import { useScenario } from "../hooks/useScenario";
import { api } from "../services/api";
import type { AC3Report, Algorithm, RunDetail } from "../types/api";
import { ALGORITHMS, ALGO_LABEL, fmt } from "../types/labels";
import ScenarioControls from "../features/allocation/ScenarioControls";
import AC3ReportView from "../features/allocation/AC3ReportView";
import RunResultView from "../features/allocation/RunResultView";
import { Button, Card, Empty, ErrorBanner, Field, Input, Pill, Select, Spinner, cx, td, th } from "../components/ui";

export default function AllocationPage() {
  const { scenarioId, version, touch } = useScenario();
  const [ac3, setAc3] = useState<AC3Report | null>(null);
  const [run, setRun] = useState<RunDetail | null>(null);
  const [alg, setAlg] = useState<Algorithm>("backtracking");
  const [seed, setSeed] = useState(42);
  const [timeLimit, setTimeLimit] = useState(10);
  const [nodeLimit, setNodeLimit] = useState(200000);
  const [iters, setIters] = useState(20000);
  const [restarts, setRestarts] = useState(5);

  useEffect(() => { setAc3(null); setRun(null); }, [scenarioId]);
  const history = useAsync(() => (scenarioId === null ? null : api.runs(scenarioId, undefined, 50)), [scenarioId, version]);

  const runAc3 = useAction(async () => { if (scenarioId !== null) { setAc3(await api.ac3(scenarioId)); touch(); } });
  const solve = useAction(async () => {
    if (scenarioId === null) return;
    const r = await api.solve(scenarioId, { algorithm: alg, seed, time_limit_s: timeLimit, node_limit: nodeLimit, max_iterations: iters, max_restarts: restarts });
    setRun(r);
    touch();
  });
  const openRun = useAction(async (id: number) => setRun(await api.run(id)));
  const commit = useAction(async () => {
    if (!run) return;
    await api.commit(run.id);
    setRun(await api.run(run.id));
    touch();
  });

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4 p-4 lg:p-6">
      <div>
        <h1 className="text-xl font-semibold">Allocation &amp; CSP</h1>
        <p className="text-sm text-ink-400">Pipeline: routing on the OSM graph → domains (unary constraints) → AC-3 → search → independent server-side validation.</p>
      </div>
      <ScenarioControls />

      {scenarioId === null ? <Empty title="Generate or load a scenario first" /> : (
        <>
          <Card title="1 · Arc consistency (AC-3)" actions={<Button variant="primary" busy={runAc3.busy} onClick={() => void runAc3.run()}>Run AC-3</Button>}>
            {runAc3.busy && <div className="flex items-center gap-2 text-sm text-ink-400"><Spinner small /> Computing travel times on the 49k-vertex graph and propagating…</div>}
            <ErrorBanner error={runAc3.error} />
            {ac3 ? <AC3ReportView r={ac3} /> : !runAc3.busy && (
              <p className="text-sm text-ink-400">AC-3 always runs before every solver. Run it here alone to inspect domain reductions and wipeouts.</p>
            )}
          </Card>

          <Card title="2 · Solve">
            <div className="flex flex-wrap items-end gap-3">
              <Field label="Algorithm">
                <Select value={alg} onChange={(e) => setAlg(e.target.value as Algorithm)}>
                  {ALGORITHMS.map((a) => <option key={a} value={a}>{ALGO_LABEL[a]}</option>)}
                </Select>
              </Field>
              <Field label="Seed"><Input type="number" className="w-24" value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></Field>
              <Field label="Time limit (s)"><Input type="number" className="w-24" min={1} max={120} value={timeLimit} onChange={(e) => setTimeLimit(Number(e.target.value))} /></Field>
              <Field label="Node limit (BT/CBJ)"><Input type="number" className="w-32" value={nodeLimit} onChange={(e) => setNodeLimit(Number(e.target.value))} /></Field>
              <Field label="MC iterations"><Input type="number" className="w-28" value={iters} onChange={(e) => setIters(Number(e.target.value))} /></Field>
              <Field label="MC restarts"><Input type="number" className="w-20" value={restarts} onChange={(e) => setRestarts(Number(e.target.value))} /></Field>
              <Button variant="primary" busy={solve.busy} onClick={() => void solve.run()}>Run {ALGO_LABEL[alg]}</Button>
            </div>
            <div className="mt-4 flex flex-col gap-3">
              <ErrorBanner error={solve.error ?? commit.error ?? openRun.error} />
              {solve.busy && <div className="flex items-center gap-2 text-sm text-ink-400"><Spinner small /> AC-3 + {ALGO_LABEL[alg]} running (≤ {timeLimit}s)…</div>}
              {run ? <RunResultView run={run} onCommit={() => void commit.run()} committing={commit.busy} />
                : !solve.busy && <p className="text-sm text-ink-400">Each run is persisted with its metrics, AC-3 statistics, environment and every slot decision.</p>}
            </div>
          </Card>

          <Card title="Run history" bodyClass="p-0">
            <div className="max-h-80 overflow-auto">
              <table className="w-full text-xs">
                <thead className="sticky top-0 bg-ink-900"><tr className="border-b border-ink-700">
                  <th className={th}>Run</th><th className={th}>Algorithm</th><th className={th}>Seed</th><th className={th}>Batch</th>
                  <th className={th}>Served</th><th className={th}>Slots</th><th className={th}>Solver time</th><th className={th}>Valid</th><th className={th} />
                </tr></thead>
                <tbody>
                  {history.data?.map((r) => (
                    <tr key={r.id} className={cx("border-b border-ink-800", run?.id === r.id && "bg-ink-800")}>
                      <td className={cx(td, "font-mono")}>#{r.id}</td>
                      <td className={td}>{ALGO_LABEL[r.algorithm]}</td>
                      <td className={cx(td, "tabular")}>{r.seed}</td>
                      <td className={cx(td, "font-mono text-ink-400")}>{r.batch_id ?? "—"}</td>
                      <td className={cx(td, "tabular")}>{r.metrics.solution_found ? `${r.metrics.incidents_fully_served}/${r.metrics.incidents_total}` : "—"}</td>
                      <td className={cx(td, "tabular")}>{r.metrics.solution_found ? `${r.metrics.slots_filled}/${r.metrics.slots_total}` : "—"}</td>
                      <td className={cx(td, "tabular")}>{fmt.ms(r.timings.solver_ms)}</td>
                      <td className={td}>{r.feasible ? <Pill color="#22c55e">ok</Pill> : <Pill color="#ef4444">no</Pill>}{r.committed && <Pill color="#60a5fa" className="ml-1">committed</Pill>}</td>
                      <td className={td}><button className="text-accent hover:underline" onClick={() => void openRun.run(r.id)}>view</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {history.data?.length === 0 && <div className="p-4 text-xs text-ink-400">No runs yet.</div>}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
