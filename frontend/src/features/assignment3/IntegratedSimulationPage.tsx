// Assignment 3 - Mode 2: Integrated Emergency Simulation.
// Source and destination are NOT chosen by the user: they come from the stored Assignment 2
// allocation (assigned unit's base -> incident location), read through /api/a3/integrated/*.
// Assignment 2 is only read; reassignment is a recommendation from its unchanged CSP pipeline.
import { Fragment, useEffect, useMemo, useState } from "react";
import { CircleMarker, Polyline, Tooltip, useMap } from "react-leaflet";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorBanner, Field, Input, Pill, Select, SimBadge, Spinner, Stat, cx, td, th } from "../../components/ui";
import { useAsync } from "../../hooks/useAsync";
import { useScenario } from "../../hooks/useScenario";
import AdversarialMap, { MapLegend } from "../../map/AdversarialMap";
import { a3api } from "../../services/a3api";
import type {
  A3Algorithm, CompletionStatus, EdgeRecord, EpisodeResult, IntegratedAlgorithmResult, IntegratedIncident,
  IntegratedParams, IntegratedRunRef, IntegratedSlot, IntegratedSourceScenario, IntegratedUnit, IntegratedVehicle, LatLng,
} from "../../types/a3";
import { CondTable, AlgoDot, SourceBadge } from "./parts";
import { RoadInspector, TurnDetail, TurnLog } from "./A3GamePage";
import { A3_ALGOS, A3_COLOR, A3_LABEL, KIND_LABEL, TERMINATION_LABEL, baseCond, n2, replayAt } from "./a3model";
import { type DisruptionMark, type ReroutePoint, disruptionMarks, fmtLatLng, midpoint, reroutePoints, stepCaption } from "./integratedModel";

type Cfg = Omit<IntegratedParams, "scenario_id" | "run_id" | "incident_code" | "units">;

const DEFAULT_CFG: Cfg = {
  algorithms: ["minimax", "alphabeta", "mcts"], disruption_scenario: "combined", seed: 1, depth: 3,
  rollouts: 200, policy: "greedy", max_branch: 3, disruption_budget: 4, carry_a2_closures: true,
  evaluate_reassignment: true, reassignment_algorithm: "backtracking",
};

const STATUS_STYLE: Record<CompletionStatus, { color: string; label: string }> = {
  served: { color: "#22c55e", label: "Served in window" },
  late: { color: "#f59e0b", label: "Late (window missed)" },
  failed: { color: "#ef4444", label: "Could not reach" },
};
const PRIORITY_STYLE: Record<string, { color: string; label: string }> = {
  super_emergency: { color: "#ef4444", label: "Super-emergency" },
  emergency: { color: "#f59e0b", label: "Emergency" },
  less_urgent: { color: "#60a5fa", label: "Less urgent" },
};

/** One simulated resource (vehicle) of one emergency, kept so switching back is instant. */
interface CacheEntry {
  vehicle: IntegratedVehicle;
  a3RunId: number;
  cfg: Cfg;
  closures: number;
}
interface Focus { incident: string; unit: string }
interface VehicleRef { slot: IntegratedSlot; unit: IntegratedUnit }

const cacheKey = (sid: number, rid: number | null, inc: string, unit: string) => `${sid}|${rid ?? "committed"}|${inc}|${unit}`;

export default function IntegratedSimulationPage() {
  const meta = useAsync(() => a3api.meta(), []);
  const sources = useAsync(() => a3api.integratedSources(), []);
  const [scenarioId, setScenarioId] = useState<number | null>(null);
  const [runId, setRunId] = useState<number | null>(null); // null = committed assignments
  const [focus, setFocus] = useState<Focus | null>(null);
  const [q, setQ] = useState("");
  const [cfg, setCfg] = useState<Cfg>(DEFAULT_CFG);
  const [cache, setCache] = useState<Record<string, CacheEntry>>({});
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // The scenario currently selected in Assignment 2 (read from the shared provider, never changed).
  const a2ScenarioId = useScenario().scenarioId;

  // default: the scenario active in Assignment 2; else the newest one with a committed allocation
  useEffect(() => {
    if (scenarioId !== null || !sources.data?.length) return;
    const active = sources.data.find((s) => s.id === a2ScenarioId);
    const withCommit = sources.data.find((s) => s.committed_runs.length > 0);
    setScenarioId((active ?? withCommit ?? sources.data[0]).id);
  }, [sources.data, scenarioId, a2ScenarioId]);

  const alloc = useAsync(() => (scenarioId === null ? null : a3api.integratedAllocations(scenarioId, runId)), [scenarioId, runId]);
  useEffect(() => { setFocus(null); }, [scenarioId, runId]);

  const scenario = sources.data?.find((s) => s.id === scenarioId);
  const committedElsewhere = (sources.data ?? []).filter((s) => s.id !== scenarioId && s.committed_runs.length > 0);
  const switchScenario = (id: number, run: number | null = null) => { setScenarioId(id); setRunId(run); };
  const emergencies = useMemo(() => alloc.data?.emergencies ?? [], [alloc.data]);
  const vehiclesOf = (code: string | undefined): VehicleRef[] => {
    const e = emergencies.find((x) => x.incident.code === code);
    return e ? e.slots.filter((s) => s.status === "assigned").flatMap((s) => s.units.map((unit) => ({ slot: s, unit }))) : [];
  };
  const selected = emergencies.find((e) => e.incident.code === focus?.incident) ?? null;
  const vehicles = vehiclesOf(focus?.incident);
  const current = vehicles.find((v) => v.unit.code === focus?.unit) ?? null;
  const entryOf = (unit: string) => (scenarioId !== null && focus ? cache[cacheKey(scenarioId, runId, focus.incident, unit)] : undefined);
  const entry = current ? entryOf(current.unit.code) : undefined;
  const filtered = emergencies.filter((e) => !q || `${e.incident.code} ${e.incident.category} ${e.slots.flatMap((s) => s.units.map((u) => u.code)).join(" ")}`.toLowerCase().includes(q.toLowerCase()));

  const selectEmergency = (code: string) => setFocus({ incident: code, unit: vehiclesOf(code)[0]?.unit.code ?? "" });

  const simulate = async (units: string[], incidentCode = selected?.incident.code) => {
    if (!incidentCode || scenarioId === null || !units.length) return;
    setBusy(true); setError(null);
    try {
      for (let i = 0; i < units.length; i++) {
        setProgress(`Simulating ${units[i]} → ${incidentCode} (${i + 1}/${units.length}) · ${cfg.algorithms.map((a) => A3_LABEL[a]).join(", ")}`);
        const r = await a3api.integratedSimulate({ ...cfg, scenario_id: scenarioId, run_id: runId, incident_code: incidentCode, units: [units[i]] });
        const v = r.vehicles[0];
        for (const res of Object.values(v.algorithms)) if (res) res.episode.run_id = r.run_id;
        setCache((c) => ({ ...c, [cacheKey(scenarioId, runId, incidentCode, v.unit.code)]: { vehicle: v, a3RunId: r.run_id, cfg, closures: r.a2_closures_carried } }));
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false); setProgress(null);
    }
  };

  const toggleAlg = (a: A3Algorithm) => setCfg((c) => {
    const has = c.algorithms.includes(a);
    const next = has ? c.algorithms.filter((x) => x !== a) : A3_ALGOS.filter((x) => x === a || c.algorithms.includes(x));
    return { ...c, algorithms: next.length ? next : c.algorithms };
  });

  const simulatedEntries = vehicles.map((v) => entryOf(v.unit.code)).filter((x): x is CacheEntry => !!x);

  return (
    <div className="flex flex-col gap-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold">Integrated emergency simulation</h1>
        <SimBadge />
        <span className="text-xs text-ink-400">Assignment 2 allocation → vehicle drives on the Dhaka network → Disruption Agent attacks → coordinator reroutes → CSP re-check if the vehicle fails</span>
      </header>

      <div className="grid gap-4 2xl:grid-cols-[minmax(0,1fr)_24rem]">
        <Card title="1 · Assignment 2 allocation (read-only)" bodyClass="flex flex-col gap-3">
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Assignment 2 scenario">
              <Select aria-label="Assignment 2 scenario" value={scenarioId ?? ""} onChange={(e) => switchScenario(Number(e.target.value))}>
                {(sources.data ?? []).map((s) => (
                  <option key={s.id} value={s.id}>
                    #{s.id} · {s.name} · {s.incidents} incidents · {s.committed_runs.length ? `committed run #${s.committed_runs.join(", #")}` : "no committed allocation"}{s.id === a2ScenarioId ? " · active in Assignment 2" : ""}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Allocation result" hint="Committed = what was dispatched on the Dispatch page">
              <Select value={runId ?? ""} onChange={(e) => setRunId(e.target.value ? Number(e.target.value) : null)}>
                <option value="">Committed (dispatched) assignments</option>
                {(scenario?.runs ?? []).map((r) => (
                  <option key={r.id} value={r.id}>Run #{r.id} · {r.algorithm} · {r.committed ? "committed" : "proposal"}{r.feasible ? "" : " · infeasible"}</option>
                ))}
              </Select>
            </Field>
          </div>
          <ErrorBanner error={sources.error ?? alloc.error} />
          {sources.data && sources.data.length === 0 && (
            <Empty title="No Assignment 2 scenario yet">Generate a scenario and solve it in Assignment 2 first. Integrated mode only reads its results.</Empty>
          )}
          {alloc.loading && (
            <div className="flex items-center gap-2 text-sm text-ink-300"><Spinner small /> Loading the Assignment 2 allocation…</div>
          )}
          {!alloc.loading && alloc.data && emergencies.length === 0 && (runId === null ? (
            <NoCommittedAllocation scenarioName={`#${scenario?.id} · ${scenario?.name ?? ""}`} runs={scenario?.runs ?? []}
              committedElsewhere={committedElsewhere} onRun={(id) => setRunId(id)} onScenario={(id) => switchScenario(id)} />
          ) : (
            <Empty title={`Run #${runId} assigned no units`}>Every slot of this run is unassigned, so there is no vehicle to simulate. Choose another run or the committed assignments.</Empty>
          ))}
          {!alloc.loading && alloc.data && alloc.data.source.kind === "run" && !alloc.data.source.committed && emergencies.length > 0 && (
            <div className="rounded-lg border border-amber-400/40 bg-amber-400/10 px-3 py-2 text-xs text-amber-200">
              Showing <b>{alloc.data.source.label}</b>: a stored CSP result that was <b>not committed</b> in Assignment 2, so these units were not actually dispatched. It is read only, exactly as stored.
            </div>
          )}
          {!alloc.loading && emergencies.length > 0 && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-400">
                <span><b className="text-ink-200">{emergencies.length}</b> incidents with assigned resources · {alloc.data?.source.label}{filtered.length !== emergencies.length ? ` · ${filtered.length} shown` : ""}</span>
                <Input aria-label="Filter incidents" className="w-48" placeholder="Filter (ID, type, resource…)" value={q} onChange={(e) => setQ(e.target.value)} />
              </div>
              <div className="max-h-[26rem] overflow-auto rounded-lg border border-ink-700">
                <table className="w-full text-xs" aria-label="Assigned incidents">
                  <thead className="sticky top-0 z-10 bg-ink-900"><tr>
                    {["Incident ID", "Type", "Priority", "Assigned resource ID", "Resource source location", "Emergency destination", "A2 arrival / window", ""].map((h) => <th key={h} className={th}>{h}</th>)}
                  </tr></thead>
                  <tbody>
                    {filtered.map((e) => {
                      const assigned = e.slots.filter((s) => s.status === "assigned").flatMap((s) => s.units.map((u) => ({ s, u })));
                      const arr = Math.max(...e.slots.map((s) => s.a2_travel_minutes ?? 0));
                      const isSel = focus?.incident === e.incident.code;
                      return (
                        <tr key={e.incident.code} onClick={() => selectEmergency(e.incident.code)} aria-selected={isSel}
                          className={cx("cursor-pointer border-t border-ink-700/60 hover:bg-ink-800", isSel && "bg-sky-400/10")}>
                          <td className={cx(td, "font-medium")}>{isSel && <span className="text-sky-300">▶ </span>}{e.incident.code}</td>
                          <td className={td}>{e.incident.category.replace("_", " ")}</td>
                          <td className={td}><Pill color={PRIORITY_STYLE[e.incident.priority].color}>{PRIORITY_STYLE[e.incident.priority].label}</Pill></td>
                          <td className={td}>
                            {assigned.map(({ u }) => <div key={u.code} className="whitespace-nowrap font-medium">{u.code}</div>)}
                            {e.slots.some((s) => s.status === "unassigned") && <div className="text-amber-300">+ unassigned slot(s)</div>}
                          </td>
                          <td className={cx(td, "text-ink-300")}>
                            {assigned.map(({ u }) => <div key={u.code} className="whitespace-nowrap">{u.base_name} <span className="tabular text-ink-500">({fmtLatLng(u.node_latlon)})</span></div>)}
                          </td>
                          <td className={cx(td, "tabular text-ink-300")}>{fmtLatLng(e.incident.node_latlon)}{e.incident.location_label && <div className="text-ink-500">{e.incident.location_label}</div>}</td>
                          <td className={cx(td, "tabular")}>{n2(arr, 1)} / {e.incident.window_minutes} min</td>
                          <td className={td}>
                            <Button variant={isSel ? "primary" : "secondary"} busy={busy && isSel} disabled={busy}
                              aria-label={`Simulate ${e.incident.code}`}
                              onClick={(ev) => { ev.stopPropagation(); selectEmergency(e.incident.code); void simulate(assigned.map(({ u }) => u.code), e.incident.code); }}>
                              ▶ Simulate
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <p className="text-[11px] text-ink-500">Click a row to select an incident, or <b>▶ Simulate</b> to run the adversarial simulation for all of its assigned resources.</p>
            </>
          )}
        </Card>

        <Card title="2 · Adversarial setup" bodyClass="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-2">
            <Field label="Disruption scenario" hint={meta.data?.scenarios.find((s) => s.key === cfg.disruption_scenario)?.description}>
              <Select value={cfg.disruption_scenario} onChange={(e) => setCfg({ ...cfg, disruption_scenario: e.target.value })}>
                {(meta.data?.scenarios ?? []).map((s) => <option key={s.key} value={s.key}>{s.letter}. {s.title}</option>)}
              </Select>
            </Field>
            <Field label="MIN policy">
              <Select value={cfg.policy} onChange={(e) => setCfg({ ...cfg, policy: e.target.value })}>
                <option value="greedy">Adversarial (truth-aware)</option>
                <option value="random">Random (seeded)</option>
              </Select>
            </Field>
            <Field label="Seed"><Input type="number" min={0} value={cfg.seed} onChange={(e) => setCfg({ ...cfg, seed: Number(e.target.value) })} /></Field>
            <Field label="Search depth (plies)"><Input type="number" min={1} max={8} value={cfg.depth} onChange={(e) => setCfg({ ...cfg, depth: Number(e.target.value) })} /></Field>
            <Field label="MCTS rollouts"><Input type="number" min={1} max={5000} value={cfg.rollouts} onChange={(e) => setCfg({ ...cfg, rollouts: Number(e.target.value) })} /></Field>
            <Field label="MIN budget"><Input type="number" min={0} max={12} value={cfg.disruption_budget} onChange={(e) => setCfg({ ...cfg, disruption_budget: Number(e.target.value) })} /></Field>
          </div>
          <div>
            <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-ink-400">Coordinator algorithms to compare</div>
            <div className="flex flex-wrap gap-3 text-sm">
              {A3_ALGOS.map((a) => (
                <label key={a} className="flex items-center gap-1.5">
                  <input type="checkbox" checked={cfg.algorithms.includes(a)} onChange={() => toggleAlg(a)} /><AlgoDot alg={a} />
                </label>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-ink-300">
            <input type="checkbox" checked={cfg.carry_a2_closures} onChange={(e) => setCfg({ ...cfg, carry_a2_closures: e.target.checked })} />
            Start with the Assignment 2 scenario&apos;s road closures already closed
          </label>
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-300">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={cfg.evaluate_reassignment} onChange={(e) => setCfg({ ...cfg, evaluate_reassignment: e.target.checked })} />
              If a vehicle fails, re-check with the Assignment 2 CSP using
            </label>
            <Select className="w-40" value={cfg.reassignment_algorithm} disabled={!cfg.evaluate_reassignment}
              onChange={(e) => setCfg({ ...cfg, reassignment_algorithm: e.target.value as Cfg["reassignment_algorithm"] })}>
              <option value="backtracking">Backtracking + FC</option>
              <option value="cbj">CBJ</option>
              <option value="min_conflicts">Min-Conflicts</option>
            </Select>
          </div>
          <p className="text-[11px] leading-relaxed text-ink-500">
            The vehicle moves first; the Disruption Agent acts only after execution has begun. A vehicle is judged against
            Assignment 2&apos;s response window using A2&apos;s planned arrival plus the delay the disruptions caused (measured
            against a no-disruption run of the same simulation). The CSP re-check runs in memory and is never committed.
          </p>
        </Card>
      </div>

      {!selected && emergencies.length > 0 && (
        <Card><p className="text-sm text-ink-400">Select an emergency from the Assignment 2 allocation. Its assigned resources and locations fill in automatically.</p></Card>
      )}

      {selected && focus && (
        <>
          <FocusBar sourceLabel={alloc.data?.source.label ?? ""} scenarioLabel={scenario ? `#${scenario.id} · ${scenario.name}` : ""}
            emergencies={emergencies.map((e) => e.incident)} incident={selected.incident} vehicles={vehicles} unit={focus.unit}
            statusOf={(u) => entryOf(u)?.vehicle.algorithms} onIncident={selectEmergency}
            onUnit={(u) => setFocus({ incident: focus.incident, unit: u })} />
          <EmergencyCard incident={selected.incident} slots={selected.slots} sourceLabel={alloc.data?.source.label ?? ""}
            currentUnit={focus.unit} onUnit={(u) => setFocus({ incident: focus.incident, unit: u })}
            simulated={(u) => !!entryOf(u)} busy={busy} progress={progress} nAlgs={cfg.algorithms.length}
            onRunOne={() => current && simulate([current.unit.code])} onRunAll={() => simulate(vehicles.map((v) => v.unit.code))} />
          <ErrorBanner error={error} />
          {simulatedEntries.length > 0 && <ComparisonCard incident={selected.incident} entries={simulatedEntries} total={vehicles.length} />}
          {current && entry ? (
            <VehicleView key={cacheKey(scenarioId ?? 0, runId, focus.incident, current.unit.code) + entry.a3RunId}
              entry={entry} incident={selected.incident} scenarioId={scenarioId ?? 0} runId={runId} />
          ) : current && (
            <Card>
              <p className="text-sm text-ink-300">
                <b>{current.unit.code}</b> → <b>{selected.incident.code}</b> has not been simulated yet.
                Press <b>Simulate {current.unit.code}</b> above (or simulate all resources of this emergency).
              </p>
            </Card>
          )}
        </>
      )}
    </div>
  );
}

/** Shown instead of an empty table when the scenario has no committed CSP allocation. Offers only
 *  read-only alternatives; committing stays an Assignment 2 action. */
function NoCommittedAllocation({ scenarioName, runs, committedElsewhere, onRun, onScenario }: {
  scenarioName: string; runs: IntegratedRunRef[]; committedElsewhere: IntegratedSourceScenario[];
  onRun: (id: number) => void; onScenario: (id: number) => void;
}) {
  const newest = runs[0];
  return (
    <div role="alert" className="rounded-lg border border-amber-400/50 bg-amber-400/10 p-4 text-sm">
      <div className="font-semibold text-amber-200">No committed CSP assignments in scenario {scenarioName}</div>
      <p className="mt-1 text-ink-200">
        Integrated mode simulates what Assignment 2 actually <b>dispatched</b>, i.e. the assignments of a <b>committed</b> CSP run.
        {runs.length
          ? <> This scenario has <b>{runs.length}</b> stored CSP run{runs.length === 1 ? "" : "s"}, but none was committed, so no resource has been dispatched yet.</>
          : <> No CSP run has been solved for this scenario yet.</>}
      </p>
      <div className="mt-3 flex flex-col gap-2">
        <div className="text-ink-300">
          • To use dispatched assignments: commit a run in Assignment 2 (<Link className="text-sky-300 underline" to="/">Dashboard</Link> → Commit proposal,
          or the <Link className="text-sky-300 underline" to="/dispatch">Dispatch</Link> page), then return here. Integrated mode never commits for you.
        </div>
        {newest && (
          <div className="flex flex-wrap items-center gap-2 text-ink-300">
            • Or view a stored run read-only:
            <Button onClick={() => onRun(newest.id)}>Use newest run #{newest.id} ({newest.algorithm}, not committed)</Button>
          </div>
        )}
        {committedElsewhere.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-ink-300">
            • Or switch to a scenario that has a committed allocation:
            {committedElsewhere.map((s) => (
              <Button key={s.id} onClick={() => onScenario(s.id)}>#{s.id} · {s.name} (committed run #{s.committed_runs.join(", #")})</Button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

/** Sticky header naming exactly what is being simulated, with switchers for emergency and resource. */
function FocusBar({ sourceLabel, scenarioLabel, emergencies, incident, vehicles, unit, statusOf, onIncident, onUnit }: {
  sourceLabel: string; scenarioLabel: string; emergencies: IntegratedIncident[]; incident: IntegratedIncident;
  vehicles: VehicleRef[]; unit: string; statusOf: (u: string) => IntegratedVehicle["algorithms"] | undefined;
  onIncident: (code: string) => void; onUnit: (code: string) => void;
}) {
  const ei = emergencies.findIndex((e) => e.code === incident.code);
  const vi = vehicles.findIndex((v) => v.unit.code === unit);
  const cur = vehicles[vi];
  return (
    <div data-testid="focus-bar" className="sticky top-0 z-[1100] rounded-xl border border-sky-400/40 bg-ink-950/95 px-4 py-3 shadow-lg backdrop-blur">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-widest text-sky-300">
        <span className="font-bold">Now simulating</span>
        <span className="text-ink-400 normal-case tracking-normal">A2 scenario {scenarioLabel} · {sourceLabel}</span>
      </div>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.3fr)]">
        <div className="flex flex-col gap-1">
          <span className="text-[11px] uppercase tracking-wide text-ink-400">Emergency (destination)</span>
          <div className="flex items-center gap-1">
            <Button aria-label="Previous emergency" disabled={ei <= 0} onClick={() => onIncident(emergencies[ei - 1].code)}>◀</Button>
            <Select aria-label="Emergency" value={incident.code} onChange={(e) => onIncident(e.target.value)}>
              {emergencies.map((e) => <option key={e.code} value={e.code}>{e.code} · {PRIORITY_STYLE[e.priority].label} · {e.category.replace("_", " ")}</option>)}
            </Select>
            <Button aria-label="Next emergency" disabled={ei >= emergencies.length - 1} onClick={() => onIncident(emergencies[ei + 1].code)}>▶</Button>
          </div>
        </div>
        <div className="flex flex-col gap-1">
          <span className="text-[11px] uppercase tracking-wide text-ink-400">Allocated resource (source)</span>
          <div className="flex items-center gap-1">
            <Button aria-label="Previous resource" disabled={vi <= 0} onClick={() => onUnit(vehicles[vi - 1].unit.code)}>◀</Button>
            <Select aria-label="Allocated resource" value={unit} onChange={(e) => onUnit(e.target.value)}>
              {vehicles.map((v) => {
                const st = statusOf(v.unit.code);
                return <option key={v.unit.code} value={v.unit.code}>{v.unit.code} · {v.slot.slot_id.split("/")[1]}{st ? " · simulated" : ""}</option>;
              })}
            </Select>
            <Button aria-label="Next resource" disabled={vi >= vehicles.length - 1} onClick={() => onUnit(vehicles[vi + 1].unit.code)}>▶</Button>
          </div>
        </div>
        <div className="text-sm">
          {cur && (
            <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
              <span className="text-ink-400">Allocation</span>
              <span><b>{cur.unit.code}</b> ({cur.unit.rtype}) → <b>{incident.code}</b> · slot {cur.slot.slot_id}</span>
              <span className="text-ink-400">From</span>
              <span>{cur.unit.base_name} <span className="tabular text-ink-400">({fmtLatLng(cur.unit.node_latlon)})</span></span>
              <span className="text-ink-400">To</span>
              <span>{incident.code} {incident.category.replace("_", " ")} <span className="tabular text-ink-400">({fmtLatLng(incident.node_latlon)})</span></span>
              <span className="text-ink-400">A2 plan</span>
              <span className="tabular">arrive in {n2(cur.slot.a2_travel_minutes, 1)} min · window {incident.window_minutes} min</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function EmergencyCard({ incident, slots, sourceLabel, currentUnit, onUnit, simulated, busy, progress, nAlgs, onRunOne, onRunAll }: {
  incident: IntegratedIncident; slots: IntegratedSlot[]; sourceLabel: string; currentUnit: string; onUnit: (u: string) => void;
  simulated: (u: string) => boolean; busy: boolean; progress: string | null; nAlgs: number; onRunOne: () => void; onRunAll: () => void;
}) {
  const nVehicles = slots.reduce((s, x) => s + (x.status === "assigned" ? x.units.length : 0), 0);
  return (
    <Card title={`3 · Emergency ${incident.code} and its allocated resources`} actions={<span className="text-xs text-ink-400">from {sourceLabel}</span>}>
      <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3 lg:grid-cols-6">
        <KV k="Emergency ID" v={incident.code} />
        <KV k="Priority" v={<Pill color={PRIORITY_STYLE[incident.priority].color}>{PRIORITY_STYLE[incident.priority].label}</Pill>} />
        <KV k="Category" v={`${incident.category.replace("_", " ")} (severity ${incident.severity})`} />
        <KV k="Destination location" v={<span title={`road vertex ${incident.node}`}>{fmtLatLng(incident.node_latlon)}</span>} />
        <KV k="Response window" v={`${incident.window_minutes} min`} />
        <KV k="A2 status" v={incident.status} />
      </div>
      <table className="mt-3 w-full text-xs">
        <thead><tr><th className={th}></th><th className={th}>Slot</th><th className={th}>Assigned resource</th><th className={th}>Source (base)</th><th className={th}>Source location</th><th className={th}>Destination location</th><th className={th}>A2 planned arrival</th><th className={th}>Simulated</th></tr></thead>
        <tbody>
          {slots.map((s) => s.units.length ? s.units.map((u) => (
            <tr key={s.slot_id + u.code} onClick={() => onUnit(u.code)}
              className={cx("cursor-pointer border-t border-ink-700/60 hover:bg-ink-800", u.code === currentUnit && "bg-sky-400/10")}>
              <td className={td}>{u.code === currentUnit ? <span className="text-sky-300">▶</span> : ""}</td>
              <td className={td}>{s.slot_id}</td>
              <td className={cx(td, "font-medium")}>{u.code} <span className="text-ink-400">({u.rtype}{u.team_size ? `, ${u.team_size} persons` : ""})</span></td>
              <td className={td}>{u.base_name} <span className="text-ink-500">({u.base_id}, {u.base_source})</span></td>
              <td className={cx(td, "tabular")} title={`road vertex ${u.node}`}>{fmtLatLng(u.node_latlon)}</td>
              <td className={cx(td, "tabular")} title={`road vertex ${incident.node}`}>{fmtLatLng(incident.node_latlon)}</td>
              <td className={cx(td, "tabular")}>{n2(s.a2_travel_minutes, 1)} min · {n2(s.a2_distance_km, 2)} km</td>
              <td className={td}>{simulated(u.code) ? <span className="text-emerald-300">yes</span> : <span className="text-ink-500">not yet</span>}</td>
            </tr>
          )) : (
            <tr key={s.slot_id} className="border-t border-ink-700/60 text-ink-500">
              <td className={td}></td><td className={td}>{s.slot_id}</td><td className={td} colSpan={6}>Unassigned in Assignment 2 – {s.a2_reason}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button variant="primary" busy={busy} disabled={!currentUnit} onClick={onRunOne}>
          Simulate {currentUnit} ({nAlgs} algorithm{nAlgs === 1 ? "" : "s"})
        </Button>
        {nVehicles > 1 && <Button busy={busy} onClick={onRunAll}>Simulate all {nVehicles} resources of {incident.code}</Button>}
        {progress && <span className="flex items-center gap-2 text-xs text-ink-300"><Spinner small /> {progress}</span>}
        {!progress && <span className="text-[11px] text-ink-500">Full Dhaka network; a few seconds to a minute per resource (Minimax is the slowest). Results are kept, so you can switch back and forth.</span>}
      </div>
    </Card>
  );
}

function ComparisonCard({ incident, entries, total }: { incident: IntegratedIncident; entries: CacheEntry[]; total: number }) {
  const algs = A3_ALGOS.filter((a) => entries.some((e) => e.vehicle.algorithms[a]));
  const rows = algs.map((a) => {
    const rs = entries.map((e) => e.vehicle.algorithms[a]).filter((x): x is IntegratedAlgorithmResult => !!x);
    const sum = (f: (r: IntegratedAlgorithmResult) => number | null | undefined) => rs.reduce((s, r) => s + (f(r) ?? 0), 0);
    return {
      a, n: rs.length, served: rs.filter((r) => r.completion.status === "served").length,
      late: rs.filter((r) => r.completion.status === "late").length, failed: rs.filter((r) => r.completion.status === "failed").length,
      cost: sum((r) => r.episode.final_route.actual_cost), delay: sum((r) => r.completion.disruption_delay_minutes),
      reroutes: sum((r) => r.episode.reroutes), disruptions: sum((r) => Object.values(r.episode.disruptions).reduce((x, y) => x + y, 0)),
      nodes: sum((r) => r.episode.totals.nodes_visited), pruned: sum((r) => r.episode.totals.pruned_branches),
      rollouts: sum((r) => r.episode.totals.rollouts), ms: sum((r) => r.episode.totals.runtime_ms),
      reassign: rs.filter((r) => r.reassignment?.evaluated).length,
    };
  });
  return (
    <Card title={<span className="flex items-center gap-2">4 · Algorithm comparison · {incident.code} <SourceBadge source="live" /></span>}
      actions={<span className="text-xs text-ink-400">{entries.length} of {total} resource(s) simulated · A3 run #{entries.map((e) => e.a3RunId).join(", #")}</span>} bodyClass="p-0 overflow-auto">
      <table className="w-full text-xs">
        <thead><tr>{["Algorithm", "Emergency completion", "Served / late / failed", "Disruption delay", "Actual route cost", "Reroutes", "Disruptions", "Nodes visited", "Pruned", "Rollouts", "Search time", "CSP re-checks"].map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((c) => (
          <tr key={c.a} className="border-t border-ink-700/60">
            <td className={td}><AlgoDot alg={c.a} /></td>
            <td className={td}>{c.served === c.n && c.n === total ? <Pill color="#22c55e">Completed</Pill> : c.served === c.n ? <Pill color="#60a5fa">On track (partly simulated)</Pill> : <Pill color="#f59e0b">At risk</Pill>}</td>
            <td className={cx(td, "tabular")}>{c.served} / {c.late} / {c.failed} <span className="text-ink-500">of {c.n}</span></td>
            <td className={cx(td, "tabular")}>{n2(c.delay, 1)} min</td>
            <td className={cx(td, "tabular")}>{n2(c.cost)}</td>
            <td className={cx(td, "tabular")}>{c.reroutes}</td>
            <td className={cx(td, "tabular")}>{c.disruptions}</td>
            <td className={cx(td, "tabular")}>{c.nodes.toLocaleString()}</td>
            <td className={cx(td, "tabular")}>{c.a === "alphabeta" ? c.pruned.toLocaleString() : "—"}</td>
            <td className={cx(td, "tabular")}>{c.a === "mcts" ? c.rollouts.toLocaleString() : "—"}</td>
            <td className={cx(td, "tabular")}>{n2(c.ms, 0)} ms</td>
            <td className={cx(td, "tabular")}>{c.reassign}</td>
          </tr>
        ))}</tbody>
      </table>
    </Card>
  );
}

const SPEEDS: [number, string][] = [[1500, "0.5×"], [900, "1×"], [450, "2×"], [200, "4×"]];

function VehicleView({ entry, incident, scenarioId, runId }: { entry: CacheEntry; incident: IntegratedIncident; scenarioId: number; runId: number | null }) {
  const veh = entry.vehicle;
  const algs = A3_ALGOS.filter((a) => veh.algorithms[a]);
  const [alg, setAlg] = useState<A3Algorithm>(algs.includes("alphabeta") ? "alphabeta" : algs[0]);
  const res = veh.algorithms[alg] as IntegratedAlgorithmResult;
  const ep = res.episode;
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(true); // the simulation plays from the start when opened
  const [speed, setSpeed] = useState(900);
  const [layer, setLayer] = useState<"actual" | "reported">("actual");
  const [edge, setEdge] = useState<number | null>(null);
  const [fly, setFly] = useState<{ point: LatLng; n: number } | null>(null);

  useEffect(() => { setStep(0); setPlaying(true); setEdge(null); }, [ep]);
  useEffect(() => {
    if (!playing) return;
    if (step >= ep.turns.length) { setPlaying(false); return; }
    const id = setTimeout(() => setStep((s) => Math.min(ep.turns.length, s + 1)), speed);
    return () => clearTimeout(id);
  }, [playing, step, speed, ep]);

  const roads = useAsync(() => a3api.integratedRoads({
    scenario_id: scenarioId, run_id: runId, incident_code: incident.code, unit: veh.unit.code,
    disruption_scenario: entry.cfg.disruption_scenario, seed: entry.cfg.seed, carry_a2_closures: entry.cfg.carry_a2_closures,
  }), [scenarioId, runId, incident.code, veh.unit.code, entry.cfg.disruption_scenario, entry.cfg.seed, entry.cfg.carry_a2_closures]);

  const replay = useMemo(() => replayAt(ep, step), [ep, step]);
  const marks = useMemo(() => disruptionMarks(ep), [ep]);
  const reroutes = useMemo(() => reroutePoints(ep), [ep]);
  const currentMark = marks.find((m) => m.step === step) ?? null;
  const shownMarks = marks.filter((m) => m.step <= step);

  // A2 closures are part of the initial state; show them before the first turn too
  const overrides = useMemo(() => {
    const m = new Map<number, EdgeRecord>();
    const byId = new Map((roads.data?.edges ?? []).map((e) => [e.id, e]));
    for (const c of roads.data?.a2_closures ?? []) {
      const e = byId.get(c.edge);
      if (!e) continue;
      const cond = { ...baseCond(e), blocked: true };
      m.set(c.edge, { edge: c.edge, name: e.name, class: e.cls, length_m: e.len, actual: cond, reported: cond, misreported: [], actual_cost: null, reported_cost: null, actual_breakdown: {} });
    }
    for (const [k, v] of replay.overrides) m.set(k, v);
    return m;
  }, [roads.data, replay]);

  const locate = (m: DisruptionMark) => { setPlaying(false); setStep(m.step); setFly({ point: m.point, n: Date.now() }); };

  return (
    <>
      <Card title={`5 · Simulation · ${veh.unit.code} → ${incident.code}`} bodyClass="flex flex-col gap-3"
        actions={<span className="text-xs text-ink-400">A3 run #{entry.a3RunId} · scenario {entry.cfg.disruption_scenario} · seed {entry.cfg.seed}</span>}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-ink-400">Coordinator algorithm:</span>
          {algs.map((a) => {
            const st = veh.algorithms[a]?.completion.status;
            return (
              <button key={a} onClick={() => setAlg(a)}
                className={cx("rounded-md border px-2 py-1 text-xs", a === alg ? "border-sky-400 bg-sky-400/10" : "border-ink-600 hover:bg-ink-800")}
                style={{ color: A3_COLOR[a] }}>
                {A3_LABEL[a]} {st && <span style={{ color: STATUS_STYLE[st].color }}>●</span>}
              </button>
            );
          })}
        </div>
        <VehicleSummary veh={veh} res={res} />
        <Playback ep={ep} step={step} setStep={(s) => { setPlaying(false); setStep(s); }} playing={playing}
          onPlay={() => { if (step >= ep.turns.length) setStep(0); setPlaying(!playing); }} speed={speed} setSpeed={setSpeed} />
        {currentMark ? (
          <div role="status" className="flex flex-wrap items-center gap-3 rounded-lg border px-3 py-2 text-sm" style={{ borderColor: currentMark.color, background: `${currentMark.color}1a` }}>
            <span className="font-bold" style={{ color: currentMark.color }}>⚠ MIN is disrupting here (D{currentMark.n})</span>
            <span>{currentMark.label}{currentMark.variant ? ` (${currentMark.variant === "over" ? "overstated" : "understated"})` : ""} on <b>{currentMark.road}</b>
              {currentMark.stretchM ? ` · ${Math.round(currentMark.stretchM)} m of road` : ""} · <span className="tabular">{fmtLatLng(currentMark.point)}</span>
              {currentMark.misleading ? " · false report: only the REPORTED layer changed" : currentMark.physical ? " · physical change: road really affected" : ""}</span>
            <Button variant="ghost" onClick={() => setFly({ point: currentMark.point, n: Date.now() })}>Locate on map</Button>
          </div>
        ) : (
          <div className="rounded-lg border border-ink-700 px-3 py-2 text-sm text-ink-300">{stepCaption(ep, step)}</div>
        )}

        <div className="grid gap-3 2xl:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="relative h-[34rem] overflow-hidden rounded-xl border border-ink-700">
            {roads.loading && <div className="absolute inset-0 z-[500] grid place-items-center bg-ink-950/40"><Spinner /></div>}
            <AdversarialMap roads={roads.data?.edges} overrides={overrides} layer={layer}
              source={ep.source_latlon} target={ep.target_latlon}
              vehicle={replay.position} plan={replay.plan} alternatives={replay.alternatives} driven={replay.driven}
              disrupted={replay.disrupted} baseline={veh.baseline.final_route.coords}
              selectedEdge={edge} onEdgeClick={setEdge} fitKey={`${veh.unit.code}|${roads.data ? 1 : 0}`}>
              <SimOverlay ep={ep} marks={shownMarks} current={currentMark} reroutes={reroutes.filter((r) => r.step <= step)}
                closures={roads.data?.a2_closures ?? []} unitLabel={`${veh.unit.code} · ${veh.unit.base_name}`}
                incidentLabel={`${incident.code} · ${incident.category.replace("_", " ")}`} fly={fly} onMark={locate} />
            </AdversarialMap>
            <div className="absolute left-12 top-2 z-[600] max-w-md rounded-md border border-ink-600 bg-ink-900/90 px-2 py-1 text-[11px] text-ink-200">
              <b>{veh.unit.code}</b> → <b>{incident.code}</b> · {A3_LABEL[alg]} · step {step}/{ep.turns.length} · {shownMarks.length} disruption(s) so far
            </div>
            <div className="absolute right-2 top-2 z-[600] flex gap-1 rounded-lg border border-ink-600 bg-ink-900/90 p-1 text-xs">
              {(["actual", "reported"] as const).map((l) => (
                <button key={l} onClick={() => setLayer(l)}
                  className={cx("rounded-md px-2 py-1", layer === l ? "bg-accent font-semibold text-ink-950" : "text-ink-300 hover:bg-ink-800")}>
                  {l === "actual" ? "Actual state" : "Reported state"}
                </button>
              ))}
            </div>
            <MarkerLegend />
          </div>
          <MinPanel marks={marks} step={step} onLocate={locate} />
        </div>
        <MapLegend />
      </Card>

      {edge !== null && roads.data && <RoadInspector edgeId={edge} roads={roads.data.edges} ep={ep} replay={replay} onClose={() => setEdge(null)} />}
      <div className="grid gap-4 xl:grid-cols-2">
        <TurnDetail ep={ep} step={step} />
        <ReassignmentCard res={res} />
      </div>
      <DecisionLogs res={res} ep={ep} setStep={(s) => { setPlaying(false); setStep(s); }} />
      <TurnLog ep={ep} step={step} setStep={(s) => { setPlaying(false); setStep(s); }} />
    </>
  );
}

function Playback({ ep, step, setStep, playing, onPlay, speed, setSpeed }: {
  ep: EpisodeResult; step: number; setStep: (n: number) => void; playing: boolean; onPlay: () => void; speed: number; setSpeed: (n: number) => void;
}) {
  const t = step > 0 ? ep.turns[step - 1] : null;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-ink-700 bg-ink-900/60 px-3 py-2">
      <Button onClick={() => setStep(0)} disabled={step === 0} aria-label="First step">⏮</Button>
      <Button onClick={() => setStep(Math.max(0, step - 1))} disabled={step === 0} aria-label="Previous step">◀</Button>
      <Button variant="primary" onClick={onPlay} aria-label={playing ? "Pause" : "Play"}>{playing ? "⏸ Pause" : step >= ep.turns.length ? "↻ Replay" : "▶ Play"}</Button>
      <Button onClick={() => setStep(Math.min(ep.turns.length, step + 1))} disabled={step === ep.turns.length} aria-label="Next step">▶</Button>
      <Button onClick={() => setStep(ep.turns.length)} disabled={step === ep.turns.length} aria-label="Last step">⏭</Button>
      <input type="range" min={0} max={ep.turns.length} value={step} onChange={(e) => setStep(Number(e.target.value))}
        className="min-w-[10rem] flex-1 accent-sky-400" aria-label="Simulation step" />
      <Select aria-label="Speed" className="w-20" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
        {SPEEDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </Select>
      <span className="tabular w-56 text-xs text-ink-300">
        step {step}/{ep.turns.length}{t ? ` · ${t.player === "MAX" ? "MAX coordinator" : "MIN disruption"} · ${KIND_LABEL[t.kind] ?? t.kind}` : " · initial state"}
      </span>
    </div>
  );
}

/** Map layer: numbered MIN disruption markers, reroute points, A2 closures and endpoint labels. */
function SimOverlay({ ep, marks, current, reroutes, closures, unitLabel, incidentLabel, fly, onMark }: {
  ep: EpisodeResult; marks: DisruptionMark[]; current: DisruptionMark | null; reroutes: ReroutePoint[];
  closures: { edge: number; coords: LatLng[] }[]; unitLabel: string; incidentLabel: string;
  fly: { point: LatLng; n: number } | null; onMark: (m: DisruptionMark) => void;
}) {
  const map = useMap();
  useEffect(() => {
    if (fly) map.flyTo(fly.point, Math.max(map.getZoom(), 16), { duration: 0.6 });
  }, [fly, map]);
  return (
    <>
      {closures.map((c) => {
        const p = midpoint([c.coords]);
        return p && (
          <CircleMarker key={`cl${c.edge}`} center={p} radius={5} pathOptions={{ color: "#450a0a", weight: 2, fillColor: "#b91c1c", fillOpacity: 1 }}>
            <Tooltip>Assignment 2 road closure (closed before dispatch)</Tooltip>
          </CircleMarker>
        );
      })}
      {reroutes.map((r) => (
        <CircleMarker key={`rr${r.step}`} center={r.point} radius={6} pathOptions={{ color: "#0b111b", weight: 2, fillColor: "#38bdf8", fillOpacity: 1 }}>
          <Tooltip>Turn {r.turn}: coordinator {r.kind === "reroute" ? "rerouted" : "took an alternative road"} here</Tooltip>
        </CircleMarker>
      ))}
      {marks.map((m) => {
        const cur = current?.n === m.n;
        return (
          <Fragment key={`d${m.n}`}>
            {cur && <Polyline positions={m.coords} interactive={false} pathOptions={{ color: m.color, weight: 16, opacity: 0.35 }} />}
            <CircleMarker center={m.point} radius={cur ? 13 : 9} eventHandlers={{ click: () => onMark(m) }}
              pathOptions={{ color: cur ? "#ffffff" : "#0b111b", weight: cur ? 3 : 2, fillColor: m.color, fillOpacity: 1 }}>
              <Tooltip permanent direction="right" offset={[10, 0]}>
                {cur ? "MIN disrupting here · " : ""}D{m.n} · T{m.turn} · {m.label}
              </Tooltip>
            </CircleMarker>
          </Fragment>
        );
      })}
      <CircleMarker center={ep.source_latlon} radius={11} pathOptions={{ color: "#22c55e", weight: 2, fillOpacity: 0 }}>
        <Tooltip permanent direction="left" offset={[-10, 0]}>Source: {unitLabel}</Tooltip>
      </CircleMarker>
      <CircleMarker center={ep.target_latlon} radius={11} pathOptions={{ color: "#ef4444", weight: 2, fillOpacity: 0 }}>
        <Tooltip permanent direction="right" offset={[10, 0]}>Emergency: {incidentLabel}</Tooltip>
      </CircleMarker>
    </>
  );
}

function MarkerLegend() {
  const items: [string, string][] = [
    ["#ef4444", "MIN: road blocked"], ["#fb923c", "MIN: congestion / waterlogging changed"],
    ["#e879f9", "MIN: false report (misinformation)"], ["#38bdf8", "Coordinator rerouted here"], ["#b91c1c", "A2 closure (pre-existing)"],
  ];
  return (
    <ul className="absolute bottom-2 right-2 z-[600] rounded-md border border-ink-600 bg-ink-900/90 px-2 py-1.5 text-[10px] text-ink-200">
      {items.map(([c, l]) => <li key={l} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full ring-1 ring-ink-950" style={{ background: c }} />{l}</li>)}
    </ul>
  );
}

/** Every place where MIN disrupted, with what it did; click to jump the replay and the map there. */
function MinPanel({ marks, step, onLocate }: { marks: DisruptionMark[]; step: number; onLocate: (m: DisruptionMark) => void }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="flex max-h-[34rem] flex-col overflow-hidden rounded-xl border border-ink-700 bg-ink-900/80">
      <div className="border-b border-ink-700/70 px-3 py-2 text-[13px] font-semibold uppercase tracking-wide text-ink-300">Where MIN disrupted ({marks.length})</div>
      {marks.length === 0 ? <p className="p-3 text-xs text-ink-400">The Disruption Agent did not change any road in this run.</p> : (
        <ol className="flex-1 overflow-auto">
          {marks.map((m) => {
            const happened = m.step <= step;
            const cur = m.step === step;
            return (
              <li key={m.n} className={cx("border-b border-ink-800 px-3 py-2 text-xs", cur && "bg-white/5", !happened && "opacity-50")}>
                <div className="flex items-center gap-2">
                  <span className="grid h-5 w-5 place-items-center rounded-full text-[10px] font-bold text-ink-950" style={{ background: m.color }}>{m.n}</span>
                  <span className="font-medium">{m.label}{m.variant ? ` (${m.variant === "over" ? "overstated" : "understated"})` : ""}</span>
                  <span className="ml-auto text-ink-500">turn {m.turn}{happened ? "" : " · upcoming"}</span>
                </div>
                <div className="mt-1 text-ink-300">{m.road}{m.stretchM ? ` · ${Math.round(m.stretchM)} m` : ""}</div>
                <div className="tabular text-ink-500">{fmtLatLng(m.point)} · {m.misleading ? "REPORTED layer only (lie)" : "ACTUAL + REPORTED (physical)"}</div>
                <div className="mt-1 flex gap-2">
                  <button className="text-sky-300 hover:underline" onClick={() => onLocate(m)}>Show on map</button>
                  {m.turnData.before && <button className="text-ink-400 hover:underline" onClick={() => setOpen(open === m.n ? null : m.n)}>{open === m.n ? "Hide values" : "Before / after"}</button>}
                </div>
                {open === m.n && m.turnData.before && m.turnData.after && (
                  <div className="mt-2 grid gap-2">
                    <div><div className="text-[10px] uppercase text-ink-500">Before</div><CondTable actual={m.turnData.before.actual} reported={m.turnData.before.reported} /></div>
                    <div><div className="text-[10px] uppercase text-ink-500">After</div><CondTable actual={m.turnData.after.actual} reported={m.turnData.after.reported} /></div>
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}

function VehicleSummary({ veh, res }: { veh: IntegratedVehicle; res: IntegratedAlgorithmResult }) {
  const c = res.completion;
  const st = STATUS_STYLE[c.status];
  return (
    <div className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Completion status" value={<span style={{ color: st.color }}>{st.label}</span>} sub={TERMINATION_LABEL[c.termination] ?? c.termination} />
        <Stat label="A2 planned arrival" value={`${n2(c.a2_planned_arrival_minutes, 1)} min`} sub={`window ${c.window_minutes} min`} />
        <Stat label="Disruption delay" value={c.disruption_delay_minutes === null ? "—" : `${c.disruption_delay_minutes >= 0 ? "+" : ""}${n2(c.disruption_delay_minutes, 1)} min`} sub={`sim ${n2(c.sim_arrival_minutes, 1)} vs no-disruption ${n2(c.sim_baseline_arrival_minutes, 1)} min`} />
        <Stat label="Projected arrival" value={c.projected_arrival_minutes === null ? "—" : `${n2(c.projected_arrival_minutes, 1)} min`} accent={st.color} />
        <Stat label="Reroutes" value={res.rerouting_history.length} sub={`${res.disruption_events.length} disruption(s)`} />
        <Stat label="Final route" value={`${n2(res.episode.final_route.km, 2)} km`} sub={`actual cost ${n2(res.episode.final_route.actual_cost)} · est. ${n2(res.episode.final_route.estimated_cost)}`} />
      </div>
      <p className="text-xs text-ink-300">{c.reason}{veh.joint_with.length ? ` · joint deployment with ${veh.joint_with.join(", ")}` : ""}</p>
    </div>
  );
}

function ReassignmentCard({ res }: { res: IntegratedAlgorithmResult }) {
  const r = res.reassignment;
  if (!res.completion.needs_reassignment) {
    return <Card title="Reassignment check"><p className="text-sm text-ink-300">Not needed: the assigned vehicle still serves the emergency within Assignment 2&apos;s response window.</p></Card>;
  }
  if (!r) return <Card title="Reassignment check"><p className="text-sm text-ink-400">Reassignment evaluation was switched off for this run.</p></Card>;
  if (!r.evaluated) return <Card title="Reassignment check"><p className="text-sm text-amber-300">{r.note}</p></Card>;
  const rec = { reassign: ["#22c55e", "Reassign – a replacement unit is available"], partial_reassignment: ["#f59e0b", "Partial – only some slots can be covered"], no_alternative: ["#ef4444", "No alternative unit can serve in time"] }[r.recommendation ?? "no_alternative"];
  return (
    <Card title="Reassignment check · Assignment 2 CSP" actions={<span className="text-[10px] font-bold tracking-widest text-ink-400">RECOMMENDATION · NOT COMMITTED</span>}>
      <div className="mb-2"><Pill color={rec[0]}>{rec[1]}</Pill></div>
      <table className="w-full text-xs">
        <thead><tr><th className={th}>Slot</th><th className={th}>Proposed unit(s)</th><th className={th}>Arrival</th><th className={th}>CSP explanation</th></tr></thead>
        <tbody>{(r.slots ?? []).map((s) => (
          <tr key={s.slot_id} className="border-t border-ink-700/60">
            <td className={td}>{s.slot_id}</td>
            <td className={cx(td, "font-medium")}>{s.units.length ? s.units.join(" + ") : "—"}</td>
            <td className={cx(td, "tabular")}>{s.travel_minutes === null ? "—" : `${n2(s.travel_minutes, 1)} min`}</td>
            <td className={cx(td, "text-ink-300")}>{s.reason}</td>
          </tr>
        ))}</tbody>
      </table>
      <p className="mt-2 text-[11px] text-ink-500">
        {r.interface}. Excluded {r.excluded_units?.length ?? 0} unit(s) busy in this allocation (incl. the failed vehicle);
        {" "}{r.learned_closures ?? 0} closure(s) learned during the episode added to A2&apos;s road conditions. {r.units_available} unit(s) free · {n2(r.runtime_ms, 0)} ms.
      </p>
    </Card>
  );
}

function DecisionLogs({ res, ep, setStep }: { res: IntegratedAlgorithmResult; ep: EpisodeResult; setStep: (n: number) => void }) {
  // index of a turn in ep.turns, so a row can jump the replay there
  const idx = (player: "MAX" | "MIN", turn: number) => ep.turns.findIndex((t) => t.player === player && t.turn === turn) + 1;
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card title="Adversary vs coordinator decisions" bodyClass="p-0 max-h-72 overflow-auto">
        <table className="w-full text-xs"><thead className="sticky top-0 bg-ink-900"><tr><th className={th}>Turn</th><th className={th}>Coordinator (MAX)</th><th className={th}>Adversary (MIN)</th></tr></thead>
          <tbody>{res.coordinator_decisions.map((c) => {
            const m = res.adversary_decisions.find((a) => a.turn === c.turn);
            return (
              <tr key={c.turn} className="border-t border-ink-700/60">
                <td className={cx(td, "tabular")}>{c.turn}</td>
                <td className={td}><button className="text-left hover:underline" onClick={() => setStep(idx("MAX", c.turn))}><span className="text-sky-300">{KIND_LABEL[c.decision] ?? c.decision}</span> <span className="text-ink-500">· est. {n2(c.planned_estimated_cost)} · {c.nodes_visited} nodes</span></button></td>
                <td className={td}>{m ? <button className="text-left hover:underline" onClick={() => setStep(idx("MIN", m.turn))}><span className={m.action === "no_disruption" ? "text-ink-500" : "text-rose-300"}>{KIND_LABEL[m.action] ?? m.action}</span>{m.road ? <span className="text-ink-500"> · {m.road}</span> : null}</button> : "—"}</td>
              </tr>
            );
          })}</tbody></table>
      </Card>
      <Card title="Rerouting history" bodyClass="p-0 max-h-72 overflow-auto">
        {res.rerouting_history.length === 0 ? <p className="p-3 text-xs text-ink-400">The coordinator kept its route; no rerouting was needed.</p> : (
          <table className="w-full text-xs"><thead className="sticky top-0 bg-ink-900"><tr><th className={th}>Turn</th><th className={th}>Decision</th><th className={th}>Triggered by</th></tr></thead>
            <tbody>{res.rerouting_history.map((r) => (
              <tr key={r.turn} onClick={() => setStep(idx("MAX", r.turn))} className="cursor-pointer border-t border-ink-700/60 hover:bg-ink-800">
                <td className={cx(td, "tabular")}>{r.turn}</td>
                <td className={td}>{KIND_LABEL[r.decision] ?? r.decision} <span className="text-ink-500">· new est. {n2(r.planned_estimated_cost)}</span></td>
                <td className={cx(td, "text-ink-400")}>{r.after_disruption ? `${KIND_LABEL[r.after_disruption.action] ?? r.after_disruption.action} (turn ${r.after_disruption.turn})` : "—"}</td>
              </tr>))}</tbody></table>)}
      </Card>
    </div>
  );
}

function KV({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-ink-400">{k}</div>
      <div className="font-medium text-ink-100">{v}</div>
    </div>
  );
}
