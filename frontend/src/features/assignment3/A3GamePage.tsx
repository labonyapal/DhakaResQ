import { Suspense, lazy, useCallback, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Button, Card, ErrorBanner, Field, Input, Select, SimBadge, Spinner, cx, td, th } from "../../components/ui";
import { useAction, useAsync } from "../../hooks/useAsync";
import AdversarialMap, { MapLegend } from "../../map/AdversarialMap";
import { a3api } from "../../services/a3api";
import type { A3Algorithm, EpisodeParams, EpisodeResult, LatLng, MaxTurn, MinTurn, Turn } from "../../types/a3";
import { A3_ALGOS, A3_LABEL, KIND_LABEL, TERMINATION_LABEL, baseCond, n2, replayAt } from "./a3model";
import { AlgoDot, CondTable, GameFields, SourceBadge, StatsGrid } from "./parts";

// Mode 2 is loaded on demand so Mode 1 (the standalone console below) is unaffected.
const IntegratedSimulationPage = lazy(() => import("./IntegratedSimulationPage"));

type A3PageMode = "standalone" | "integrated";
const MODES: { key: A3PageMode; label: string; hint: string }[] = [
  { key: "standalone", label: "Standalone Routing Simulation", hint: "Pick or generate any source / destination" },
  { key: "integrated", label: "Integrated Emergency Simulation", hint: "Vehicles and emergencies from the Assignment 2 allocation" },
];

/** /a3 – two modes. The mode is kept in the URL (?mode=integrated) so it survives reloads. */
export default function A3GamePage() {
  const [params, setParams] = useSearchParams();
  const mode: A3PageMode = params.get("mode") === "integrated" ? "integrated" : "standalone";
  return (
    <div className="flex flex-col">
      <div role="tablist" aria-label="Assignment 3 mode" className="flex flex-wrap gap-1 border-b border-ink-700 px-4 pt-3">
        {MODES.map((m) => (
          <button key={m.key} role="tab" aria-selected={mode === m.key} title={m.hint}
            onClick={() => setParams(m.key === "standalone" ? {} : { mode: m.key })}
            className={cx("-mb-px rounded-t-lg border px-3 py-2 text-sm",
              mode === m.key ? "border-ink-700 border-b-ink-950 bg-ink-950 font-semibold text-ink-100" : "border-transparent text-ink-400 hover:text-ink-200")}>
            {m.label}
          </button>
        ))}
      </div>
      {mode === "standalone" ? <StandaloneRoutingSimulation /> : (
        <Suspense fallback={<div className="grid h-64 place-items-center"><Spinner /></div>}><IntegratedSimulationPage /></Suspense>
      )}
    </div>
  );
}

const DEFAULTS: EpisodeParams = {
  graph: "full", scenario: "combined", seed: 1, source: null, target: null, leg_m: null,
  max_branch: 3, disruption_budget: 4, algorithm: "alphabeta", depth: 4, rollouts: 200, policy: "greedy",
};

export function StandaloneRoutingSimulation() {
  const meta = useAsync(() => a3api.meta(), []);
  const [params, setParams] = useState<EpisodeParams>(DEFAULTS);
  const src: LatLng | null = params.source ? [params.source.lat, params.source.lon] : null;
  const dst: LatLng | null = params.target ? [params.target.lat, params.target.lon] : null;
  const roads = useAsync(() => a3api.roads(params.graph, params.scenario, params.seed, src, dst),
    [params.graph, params.scenario, params.seed, src?.join(), dst?.join()]);
  const [ep, setEp] = useState<EpisodeResult | null>(null);
  const [step, setStep] = useState(0);
  const [layer, setLayer] = useState<"actual" | "reported">("actual");
  const [edge, setEdge] = useState<number | null>(null);
  const [pick, setPick] = useState<"source" | "target" | null>(null);
  const [showBaseline, setShowBaseline] = useState(true);

  const runFn = useCallback(() => a3api.episode(params), [params]);
  const run = useAction(runFn);
  const onRun = async () => {
    const r = await run.run();
    if (r) { setEp(r); setStep(r.turns.length); setEdge(null); }
  };

  const onPick = async (lat: number, lon: number) => {
    const s = await a3api.snap(params.graph, lat, lon).catch(() => null);
    if (s && pick) setParams({ ...params, [pick]: { lat: s.lat, lon: s.lon } });
    setPick(null);
    setEp(null);
  };

  const replay = useMemo(() => (ep ? replayAt(ep, step) : null), [ep, step]);
  const source = ep?.source_latlon ?? roads.data?.source_latlon ?? null;
  const target = ep?.target_latlon ?? roads.data?.target_latlon ?? null;
  const stale = ep && (ep.graph.name !== params.graph || ep.scenario.key !== params.scenario || ep.seed !== params.seed);

  return (
    <div className="flex flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold">Adversarial game console</h1>
        <SimBadge />
        <span className="text-xs text-ink-400">MAX = Emergency Coordinator (ambulance / fire vehicle) · MIN = Disruption Agent · turns alternate</span>
      </header>

      <div className="grid gap-4 xl:grid-cols-[20rem_minmax(0,1fr)]">
        <Card title="Experiment setup" bodyClass="flex flex-col gap-3">
          <GameFields meta={meta.data} value={params} onChange={(v) => { setParams({ ...params, ...v }); }} legDefault={roads.data?.leg_m_default} />
          <div className="grid grid-cols-2 gap-2">
            <Field label="Algorithm (MAX)">
              <Select value={params.algorithm} onChange={(e) => setParams({ ...params, algorithm: e.target.value as A3Algorithm })}>
                {A3_ALGOS.map((a) => <option key={a} value={a}>{A3_LABEL[a]}</option>)}
              </Select>
            </Field>
            <Field label="Search depth (plies)">
              <Input type="number" min={1} max={8} value={params.depth} onChange={(e) => setParams({ ...params, depth: Number(e.target.value) })} />
            </Field>
            <Field label="MCTS rollouts">
              <Input type="number" min={1} max={5000} disabled={params.algorithm !== "mcts"} value={params.rollouts}
                onChange={(e) => setParams({ ...params, rollouts: Number(e.target.value) })} />
            </Field>
            <Field label="MIN policy">
              <Select value={params.policy} onChange={(e) => setParams({ ...params, policy: e.target.value })}>
                <option value="greedy">Adversarial (truth-aware)</option>
                <option value="random">Random (seeded)</option>
              </Select>
            </Field>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <Button variant={pick === "source" ? "primary" : "secondary"} onClick={() => setPick(pick === "source" ? null : "source")}>Pick source on map</Button>
            <Button variant={pick === "target" ? "primary" : "secondary"} onClick={() => setPick(pick === "target" ? null : "target")}>Pick destination</Button>
            {(params.source || params.target) && (
              <Button variant="ghost" onClick={() => { setParams({ ...params, source: null, target: null }); setEp(null); }}>Default endpoints</Button>
            )}
          </div>
          <Button variant="primary" busy={run.busy} onClick={onRun}>Run adversarial episode</Button>
          <p className="text-[11px] leading-relaxed text-ink-500">
            Every MAX move runs the selected search on the coordinator&apos;s <b>reported</b> information. The baseline replays the
            same conditions and seed with MIN never acting. Source and destination stay fixed for the whole experiment.
          </p>
          <ErrorBanner error={run.error ?? meta.error ?? roads.error} />
        </Card>

        <div className="flex min-w-0 flex-col gap-3">
          <div className="relative h-[34rem] overflow-hidden rounded-xl border border-ink-700">
            {roads.loading && <div className="absolute inset-0 z-[500] grid place-items-center bg-ink-950/40"><Spinner /></div>}
            <AdversarialMap
              roads={roads.data?.edges} overrides={replay?.overrides} layer={layer}
              source={source} target={target} vehicle={replay?.position ?? null}
              plan={replay?.plan} alternatives={replay?.alternatives} driven={replay?.driven}
              disrupted={replay?.disrupted}
              baseline={showBaseline && ep?.baseline ? ep.baseline.final_route.coords : null}
              selectedEdge={edge} onEdgeClick={setEdge} pickMode={pick} onPick={onPick}
              fitKey={`${params.graph}|${src?.join()}|${dst?.join()}|${roads.data ? 1 : 0}`} />
            <div className="absolute right-2 top-2 z-[600] flex gap-1 rounded-lg border border-ink-600 bg-ink-900/90 p-1 text-xs">
              {(["actual", "reported"] as const).map((l) => (
                <button key={l} onClick={() => setLayer(l)}
                  className={cx("rounded-md px-2 py-1", layer === l ? "bg-accent font-semibold text-ink-950" : "text-ink-300 hover:bg-ink-800")}>
                  {l === "actual" ? "Actual state" : "Reported state"}
                </button>
              ))}
            </div>
            {pick && <div className="absolute left-14 top-2 z-[600] rounded-md bg-amber-400/90 px-2 py-1 text-xs font-semibold text-ink-950">Click the map to set the {pick === "source" ? "source" : "destination"}</div>}
            {roads.data?.clipped_to_operating_area && (
              <div className="absolute bottom-2 left-2 z-[600] max-w-xs rounded-md bg-ink-900/90 px-2 py-1 text-[10px] text-ink-300">
                Showing {roads.data.edges.length.toLocaleString()} of {roads.data.edges_total.toLocaleString()} segments (operating area). The search uses the whole graph.
              </div>
            )}
          </div>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <MapLegend />
            <label className="flex items-center gap-2 text-xs text-ink-300">
              <input type="checkbox" checked={showBaseline} onChange={(e) => setShowBaseline(e.target.checked)} /> show no-disruption baseline
            </label>
          </div>
        </div>
      </div>

      {edge !== null && roads.data && <RoadInspector edgeId={edge} roads={roads.data.edges} ep={ep} replay={replay} onClose={() => setEdge(null)} />}

      {ep && replay ? (
        <>
          {stale && <div className="rounded-lg border border-amber-400/40 bg-amber-400/10 px-3 py-2 text-xs text-amber-200">The setup changed since this episode was run – the results below belong to the previous configuration.</div>}
          <Timeline ep={ep} step={step} setStep={setStep} />
          <div className="grid gap-4 xl:grid-cols-2">
            <TurnDetail ep={ep} step={step} />
            <BeforeAfter ep={ep} />
          </div>
          <TurnLog ep={ep} step={step} setStep={setStep} />
        </>
      ) : (
        <Card><p className="text-sm text-ink-400">Configure the experiment and press <b>Run adversarial episode</b>. Click any road segment on the map to inspect its actual and reported condition.</p></Card>
      )}
    </div>
  );
}

export function Timeline({ ep, step, setStep }: { ep: EpisodeResult; step: number; setStep: (n: number) => void }) {
  const t = step > 0 ? ep.turns[step - 1] : null;
  return (
    <Card title={<span className="flex items-center gap-2">Replay <SourceBadge source="live" /></span>}
      actions={<span className="text-xs text-ink-400">run #{ep.run_id} · {ep.algorithm_label} · {TERMINATION_LABEL[ep.termination] ?? ep.termination}</span>}>
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => setStep(0)} disabled={step === 0}>⏮</Button>
        <Button onClick={() => setStep(Math.max(0, step - 1))} disabled={step === 0}>◀</Button>
        <input type="range" min={0} max={ep.turns.length} value={step} onChange={(e) => setStep(Number(e.target.value))}
          className="min-w-[12rem] flex-1 accent-sky-400" aria-label="Turn" />
        <Button onClick={() => setStep(Math.min(ep.turns.length, step + 1))} disabled={step === ep.turns.length}>▶</Button>
        <Button onClick={() => setStep(ep.turns.length)} disabled={step === ep.turns.length}>⏭</Button>
        <span className="tabular w-48 text-xs text-ink-300">
          step {step}/{ep.turns.length}{t ? ` · ${t.player} · ${KIND_LABEL[t.kind] ?? t.kind}` : " · initial state"}
        </span>
      </div>
    </Card>
  );
}

export function TurnDetail({ ep, step }: { ep: EpisodeResult; step: number }) {
  if (step === 0) {
    const first = ep.turns[0] as MaxTurn | undefined;
    return (
      <Card title="Initial state">
        <p className="text-sm text-ink-300">Vehicle at the source. All reports are accurate (reported = actual).</p>
        {first && <p className="mt-2 text-sm text-ink-300">Initial route estimate: <b className="tabular">{n2(first.planned_route_estimated_cost)}</b> cost units ({n2(ep.initial_plan?.km, 2)} km).</p>}
      </Card>
    );
  }
  const t = ep.turns[step - 1];
  if (t.player === "MAX") return <MaxDetail t={t} />;
  const next = ep.turns[step] as MaxTurn | undefined;
  return <MinDetail t={t} response={next} />;
}

function MaxDetail({ t }: { t: MaxTurn }) {
  return (
    <Card title={<span>Turn {t.turn} · MAX – <AlgoDot alg={t.algorithm} /></span>}>
      <div className="mb-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <KV k="Decision" v={KIND_LABEL[t.kind] ?? t.kind} />
        <KV k="Estimated utility" v={n2(t.estimated_utility)} />
        <KV k="Planned route – estimated" v={n2(t.planned_route_estimated_cost)} />
        <KV k="Planned route – actual" v={n2(t.planned_route_actual_cost)} warn={(t.planned_route_actual_cost ?? 0) - (t.planned_route_estimated_cost ?? 0) > 0.01} />
        <KV k="Leg driven" v={`${n2(t.leg_km, 2)} km`} />
        <KV k="Leg cost actual / reported" v={`${n2(t.leg_actual_cost)} / ${n2(t.leg_reported_cost)}`} warn={t.misreported_segments_driven.length > 0} />
      </div>
      {!t.search_completed && <p className="mb-2 text-xs text-amber-300">{t.note}</p>}
      <StatsGrid stats={t.stats} />
      <table className="mt-3 w-full text-xs">
        <thead><tr><th className={th}>Root option</th><th className={th}>{t.algorithm === "mcts" ? "Visits" : "Minimax value"}</th><th className={th}>{t.algorithm === "mcts" ? "Mean utility" : ""}</th></tr></thead>
        <tbody>
          {t.root.map((r) => (
            <tr key={r.action} className={cx("border-t border-ink-700/60", r.action === t.action && "bg-sky-400/10")}>
              <td className={td}>{KIND_LABEL[r.kind] ?? r.kind} <span className="text-ink-500">{r.action.split(":").pop()}</span>{r.action === t.action && " ✓"}</td>
              <td className={cx(td, "tabular")}>{t.algorithm === "mcts" ? r.visits : `${r.bound ? r.bound + " " : ""}${n2(r.value)}`}</td>
              <td className={cx(td, "tabular")}>{t.algorithm === "mcts" ? n2(r.mean_utility) : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {t.misreported_segments_driven.length > 0 && (
        <p className="mt-2 text-xs text-fuchsia-300">⚠ {t.misreported_segments_driven.length} misreported segment(s) driven on this leg – the true condition is now known to the coordinator.</p>
      )}
    </Card>
  );
}

function MinDetail({ t, response }: { t: MinTurn; response?: MaxTurn }) {
  return (
    <Card title={`Turn ${t.turn} · MIN – Disruption Agent (${t.policy === "greedy" ? "adversarial" : "random"})`}>
      <div className="mb-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
        <KV k="Action" v={`${KIND_LABEL[t.kind] ?? t.kind}${t.variant ? ` (${t.variant === "over" ? "overstated" : "understated"})` : ""}`} />
        <KV k="Layer changed" v={t.layer} />
        {t.edge_name && <KV k="Road" v={`${t.edge_name}${t.edges.length > 1 ? ` (+${t.edges.length - 1} seg., ${Math.round(t.stretch_m ?? 0)} m)` : ""}`} />}
      </div>
      {t.before && t.after ? (
        <div className="grid gap-3 sm:grid-cols-2">
          <div><div className="mb-1 text-[11px] uppercase tracking-wide text-ink-400">Before</div><CondTable actual={t.before.actual} reported={t.before.reported} /></div>
          <div><div className="mb-1 text-[11px] uppercase tracking-wide text-ink-400">After</div><CondTable actual={t.after.actual} reported={t.after.reported} /></div>
        </div>
      ) : <p className="text-sm text-ink-400">The Disruption Agent did not act this turn.</p>}
      {t.misleading && <p className="mt-2 text-xs font-semibold text-fuchsia-300">Misleading: the coordinator now receives information that differs from the actual road.</p>}
      {response && (
        <p className="mt-2 text-xs text-ink-300">Coordinator response (turn {response.turn}): <b>{KIND_LABEL[response.kind] ?? response.kind}</b>, estimated route cost {n2(response.planned_route_estimated_cost)} (actual {n2(response.planned_route_actual_cost)}).</p>
      )}
    </Card>
  );
}

export function BeforeAfter({ ep }: { ep: EpisodeResult }) {
  const f = ep.final_route, b = ep.baseline?.final_route, c = ep.comparison;
  const rows: [string, string, string][] = [
    ["Actual route cost", n2(b?.actual_cost), n2(f.actual_cost)],
    ["Estimated cost (reported info)", n2(b?.estimated_cost), n2(f.estimated_cost)],
    ["Estimation gap (actual − estimated)", n2(b?.estimation_gap), n2(f.estimation_gap)],
    ["Estimated utility", n2(b?.estimated_utility), n2(f.estimated_utility)],
    ["Actual utility", n2(b?.actual_utility), n2(f.actual_utility)],
    ["Distance", `${n2(b?.km)} km`, `${n2(f.km)} km`],
    ["Travel time (actual)", `${n2(b?.actual_minutes, 1)} min`, `${n2(f.actual_minutes, 1)} min`],
    ["Reroutes", String(ep.baseline?.reroutes ?? "—"), String(ep.reroutes)],
  ];
  return (
    <Card title="Before / after – no disruption vs adversarial">
      <table className="w-full text-sm">
        <thead><tr><th className={th}>Measure</th><th className={th}>No-disruption baseline</th><th className={th}>Adversarial</th></tr></thead>
        <tbody>{rows.map(([k, x, y]) => (
          <tr key={k} className="border-t border-ink-700/60"><td className={td}>{k}</td><td className={cx(td, "tabular")}>{x}</td><td className={cx(td, "tabular")}>{y}</td></tr>
        ))}</tbody>
      </table>
      <div className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <KV k="Change in actual cost" v={c ? `${c.cost_increase >= 0 ? "+" : ""}${n2(c.cost_increase)} (${n2(c.cost_increase_pct, 1)} %)` : "—"} warn={!!c && c.cost_increase > 0} />
        <KV k="Change in est. utility" v={c ? n2(c.estimated_utility_change) : "—"} />
        <KV k="Initial plan (est. / actual t0)" v={ep.initial_plan ? `${n2(ep.initial_plan.estimated_cost)} / ${n2(ep.initial_plan.actual_cost_t0)}` : "—"} />
        <KV k="Disruptions" v={Object.entries(ep.disruptions).map(([k, v]) => `${KIND_LABEL[k] ?? k} ×${v}`).join(", ") || "none"} />
      </div>
      <div className="mt-3 text-xs text-ink-400">
        Search totals over {ep.totals.decisions} decisions: {ep.totals.nodes_visited.toLocaleString()} nodes visited, {ep.totals.nodes_expanded.toLocaleString()} expanded
        {ep.algorithm === "alphabeta" && `, ${ep.totals.pruned_branches.toLocaleString()} branches pruned`}
        {ep.algorithm === "mcts" && `, ${ep.totals.rollouts.toLocaleString()} rollouts`}, {n2(ep.totals.runtime_ms, 0)} ms search time.
      </div>
    </Card>
  );
}

export function TurnLog({ ep, step, setStep }: { ep: EpisodeResult; step: number; setStep: (n: number) => void }) {
  return (
    <Card title="Turn log" bodyClass="p-0 max-h-80 overflow-auto">
      <table className="w-full text-xs">
        <thead className="sticky top-0 bg-ink-900"><tr><th className={th}>#</th><th className={th}>Player</th><th className={th}>Action</th><th className={th}>Details</th></tr></thead>
        <tbody>
          {ep.turns.map((t: Turn, i) => (
            <tr key={i} onClick={() => setStep(i + 1)}
              className={cx("cursor-pointer border-t border-ink-700/60 hover:bg-ink-800", step === i + 1 && "bg-sky-400/10")}>
              <td className={cx(td, "tabular")}>{i + 1}</td>
              <td className={td}><span className={t.player === "MAX" ? "text-sky-300" : "text-rose-300"}>{t.player === "MAX" ? "MAX · coordinator" : "MIN · disruption"}</span></td>
              <td className={td}>{KIND_LABEL[t.kind] ?? t.kind}{t.player === "MIN" && t.variant ? ` (${t.variant})` : ""}</td>
              <td className={cx(td, "text-ink-400")}>
                {t.player === "MAX"
                  ? `est. utility ${n2(t.estimated_utility)} · ${t.stats.nodes_visited} nodes · ${n2(t.stats.runtime_ms, 0)} ms${t.misreported_segments_driven.length ? " · drove misreported road" : ""}`
                  : t.kind === "no_disruption" ? "—" : `${t.edge_name ?? ""}${t.misleading ? " · misleading report" : ""}`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}

export function RoadInspector({ edgeId, roads, ep, replay, onClose }: {
  edgeId: number; roads: { id: number; name: string; cls: string; len: number; c: number; w: number; d: number; s: number; coords: LatLng[]; oneway: number }[];
  ep: EpisodeResult | null; replay: ReturnType<typeof replayAt> | null; onClose: () => void;
}) {
  const e = roads.find((r) => r.id === edgeId);
  if (!e) return null;
  const o = replay?.overrides.get(edgeId);
  const actual = o?.actual ?? baseCond(e);
  const reported = o?.reported ?? baseCond(e);
  const history = (ep?.turns ?? []).slice(0, replay?.step ?? 0)
    .filter((t): t is MinTurn => t.player === "MIN" && t.edges.includes(edgeId));
  const mis = o?.misreported ?? [];
  return (
    <Card title={`Road inspector · segment ${edgeId}`} actions={<Button variant="ghost" onClick={onClose}>Close</Button>}>
      <div className="grid gap-4 md:grid-cols-[1fr_1.3fr]">
        <div className="text-sm">
          <div className="font-medium">{e.name || "(unnamed road)"}</div>
          <div className="text-xs text-ink-400">{e.cls} · {Math.round(e.len)} m · {e.oneway ? "one-way" : "two-way"}</div>
          <div className={cx("mt-2 inline-block rounded-md px-2 py-0.5 text-xs font-semibold", mis.length ? "bg-fuchsia-400/15 text-fuchsia-300" : "bg-emerald-400/10 text-emerald-300")}>
            {mis.length ? `Misleading report: ${mis.join(", ")}` : "Report accurate"}
          </div>
          {o && (
            <div className="mt-2 text-xs text-ink-300">Cost: actual <b className="tabular">{n2(o.actual_cost, 3)}</b> · reported <b className="tabular">{n2(o.reported_cost, 3)}</b></div>
          )}
          <div className="mt-3 text-[11px] uppercase tracking-wide text-ink-400">Disruption history (up to this step)</div>
          {history.length ? (
            <ul className="mt-1 list-disc pl-4 text-xs text-ink-300">
              {history.map((h, i) => <li key={i}>Turn {h.turn}: {KIND_LABEL[h.kind] ?? h.kind}{h.variant ? ` (${h.variant})` : ""}</li>)}
            </ul>
          ) : <p className="text-xs text-ink-500">None – initial simulated condition.</p>}
        </div>
        <CondTable actual={actual} reported={reported} />
      </div>
    </Card>
  );
}

function KV({ k, v, warn }: { k: string; v: React.ReactNode; warn?: boolean }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-ink-400">{k}</div>
      <div className={cx("tabular font-medium", warn ? "text-amber-300" : "text-ink-100")}>{v}</div>
    </div>
  );
}
