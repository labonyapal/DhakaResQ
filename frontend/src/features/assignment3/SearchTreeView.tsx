import { useEffect, useMemo, useRef, useState } from "react";
import { Button, Card, Select, cx } from "../../components/ui";
import type { A3Algorithm, DecisionResult, SearchTrace } from "../../types/a3";
import { A3_COLOR, A3_LABEL } from "./a3model";
import { SourceBadge } from "./parts";
import { SHORT_KIND, fmtV, layoutTree, nodeLabel, replay } from "./searchTreeModel";

const COL = {
  max: "#38bdf8", min: "#fb7185", active: "#fbbf24", pv: "#34d399", rollout: "#f59e0b",
  pruned: "#ef4444", ghost: "#334155", edge: "#64748b", text: "#e2e8f0", muted: "#94a3b8",
};
const SPEEDS = [
  { label: "Slow", ms: 1000, k: 1 }, { label: "Normal", ms: 450, k: 1 },
  { label: "Fast", ms: 130, k: 1 }, { label: "Very fast", ms: 40, k: 6 },
];
const ZOOMS = [0.75, 1, 1.25, 1.5, 2];

interface TraceTab { id: string; alg: A3Algorithm; label: string; trace: SearchTrace }

/** Search lab card: replays the real game tree of every algorithm that was run. */
export function SearchTreeCard({ r }: { r: DecisionResult }) {
  const tabs: TraceTab[] = [];
  for (const a of ["minimax", "alphabeta"] as const) {
    const t = r.results[a]?.trace;
    if (t) tabs.push({ id: a, alg: a, label: A3_LABEL[a], trace: t });
  }
  for (const m of r.mcts) if (m.trace) tabs.push({ id: `mcts-${m.budget}`, alg: "mcts", label: `MCTS · ${m.budget} rollouts`, trace: m.trace });
  const [sel, setSel] = useState<string>(() => (tabs.find((t) => t.alg === "alphabeta") ?? tabs[0])?.id ?? "");
  const cur = tabs.find((t) => t.id === sel) ?? tabs[0];
  if (!cur) return null;
  const seed = r.mcts.find((m) => m.trace)?.seed;

  return (
    <Card title={<span className="flex items-center gap-2">Search tree – step by step <SourceBadge source="live" /></span>}
      actions={<span className="text-xs text-ink-400">run #{r.run_id} · depth {r.depth}{seed != null ? ` · MCTS seed ${seed}` : ""}</span>}>
      <div className="mb-3 flex flex-wrap gap-1.5" role="tablist" aria-label="Algorithm tree">
        {tabs.map((t) => (
          <button key={t.id} role="tab" aria-selected={t.id === cur.id} onClick={() => setSel(t.id)}
            className={cx("rounded-md border px-3 py-1.5 text-sm font-medium",
              t.id === cur.id ? "border-transparent text-ink-950" : "border-ink-600 bg-ink-800 text-ink-200 hover:bg-ink-700")}
            style={t.id === cur.id ? { background: A3_COLOR[t.alg] } : undefined}>
            {t.label}
          </button>
        ))}
      </div>
      <TreeReplay key={cur.id} trace={cur.trace} alg={cur.alg} depth={r.depth} />
    </Card>
  );
}

function TreeReplay({ trace, alg, depth }: { trace: SearchTrace; alg: A3Algorithm; depth: number }) {
  const shape = useMemo(() => layoutTree(trace.nodes), [trace]);
  const total = trace.events.length;
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [zoom, setZoom] = useState(2); // index into ZOOMS → 125 %
  const f = useMemo(() => replay(trace, alg, shape, step), [trace, alg, shape, step]);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!playing) return;
    const sp = SPEEDS[speed];
    const t = setInterval(() => setStep((s) => {
      const n = Math.min(total, s + sp.k);
      if (n >= total) setPlaying(false);
      return n;
    }), sp.ms);
    return () => clearInterval(t);
  }, [playing, speed, total]);

  // size: readable labels for small trees, compact marks for big ones; zoom scales everything
  const L = shape.leafCount, z = ZOOMS[zoom];
  const mode = L <= 36 ? "full" : L <= 160 ? "mid" : "dense";
  const gx = mode === "full" ? 96 : mode === "mid" ? 30 : 13;
  const r = mode === "full" ? 17 : mode === "mid" ? 9 : 5.5;
  const gy = mode === "full" ? 130 : mode === "mid" ? 110 : 100;
  const padX = mode === "full" ? 150 : 110, top = 44;
  const plies = Math.max(shape.maxPly, alg === "mcts" ? depth : 0);
  const W = padX * 2 + (L - 1) * gx, H = top + plies * gy + (mode === "full" ? 80 : 50);
  const X = (id: number) => padX + shape.x[id] * gx, Y = (id: number) => top + trace.nodes[id].ply * gy;

  useEffect(() => {
    const el = box.current;
    const focus = f.active ?? f.pv[f.pv.length - 1];
    if (!el || focus == null) return;
    const x = X(focus) * z;
    if (x < el.scrollLeft + 80 || x > el.scrollLeft + el.clientWidth - 80) el.scrollLeft = x - el.clientWidth / 2;
  });

  const onPath = new Set(f.path), onPv = new Set(f.pv), justCut = new Set(f.lastCut);
  const tri = (x: number, y: number, up: boolean, rr = r) => up
    ? `${x},${y - rr * 1.25} ${x - rr * 1.3},${y + rr} ${x + rr * 1.3},${y + rr}`
    : `${x},${y + rr * 1.25} ${x - rr * 1.3},${y - rr} ${x + rr * 1.3},${y - rr}`;
  const fs = (n: number) => (mode === "full" ? n : n * 0.8);

  const edges = [], marks = [], overlay = [];
  for (const n of trace.nodes) {
    const s = f.st[n.id];
    if (alg === "mcts" && !s.seen) continue; // MCTS: the tree grows one expansion at a time
    if (n.parent != null) {
      const x1 = X(n.parent), y1 = Y(n.parent) + r, x2 = X(n.id), y2 = Y(n.id) - r;
      if (s.pruned) {
        const w = mode === "dense" ? 1.3 : 2.4;
        if (justCut.has(n.id)) edges.push(<line key={`g${n.id}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke={COL.pruned} strokeWidth={w + 7} opacity={0.25} />);
        edges.push(<line key={`e${n.id}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke={COL.pruned} strokeWidth={justCut.has(n.id) ? w + 1.2 : w} strokeDasharray="7 5" />);
        if (mode !== "dense") {
          const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
          edges.push(<g key={`s${n.id}`}><circle cx={mx} cy={my} r={fs(10)} fill="#1f0a0a" stroke={COL.pruned} strokeWidth={1.2} /><text x={mx} y={my + fs(4.5)} textAnchor="middle" fontSize={fs(13)} fill={COL.pruned}>✂</text></g>);
        }
      } else {
        let stroke = COL.ghost, w = mode === "dense" ? 0.9 : 1.6, op = 0.5;
        if (s.seen) { stroke = COL.edge; op = 0.95; }
        if (onPath.has(n.id) && onPath.has(n.parent)) { stroke = COL.active; w += 2; op = 1; }
        if (onPv.has(n.id) && onPv.has(n.parent)) { stroke = COL.pv; w += 2.6; op = 1; }
        edges.push(<line key={`e${n.id}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke={stroke} strokeWidth={w} opacity={op} />);
      }
      if (mode === "full") {
        const mx = x1 + (x2 - x1) * 0.8, my = y1 + (y2 - y1) * 0.8;
        edges.push(<text key={`l${n.id}`} x={mx} y={my - 4} fontSize={11} textAnchor="middle" fill={s.pruned ? COL.pruned : COL.muted} opacity={s.seen || s.pruned ? 1 : 0.5}>{nodeLabel(n, true)}</text>);
      }
    }
    const x = X(n.id), y = Y(n.id);
    const base = n.player === "MAX" ? COL.max : COL.min;
    let stroke = base, fill = "transparent", sw = mode === "dense" ? 1.1 : 2, op = 1;
    if (s.seen) fill = base + "33";
    if (s.done) fill = base + "66";
    if (!s.seen && !s.pruned) { stroke = COL.ghost; op = 0.6; }
    if (s.pruned) { stroke = COL.pruned; fill = COL.pruned + "22"; }
    if (onPv.has(n.id)) { stroke = COL.pv; sw += 1.6; }
    if (f.active === n.id) { stroke = COL.active; sw += 2.4; }
    const tip = [
      `${n.player} node · ply ${n.ply}`, `action: ${nodeLabel(n)}`,
      s.value != null ? `value: ${s.bound}${fmtV(s.value)}` : null,
      alg === "alphabeta" && s.seen ? `α ${fmtV(s.alpha, "-")} · β ${fmtV(s.beta, "+")}` : null,
      alg === "mcts" && s.N ? `N ${s.N} · Q ${(s.W / s.N).toFixed(3)}` : null,
      s.pruned ? "PRUNED – never searched" : null,
    ].filter(Boolean).join("\n");
    const leafBox = s.leaf && mode === "full";
    marks.push(
      <g key={`n${n.id}`} opacity={op}>
        <title>{tip}</title>
        {leafBox
          ? <rect x={x - 30} y={y - 15} width={60} height={30} rx={5} fill={fill} stroke={stroke} strokeWidth={sw} />
          : <polygon points={tri(x, y, n.player === "MAX")} fill={fill} stroke={stroke} strokeWidth={sw} strokeLinejoin="round" />}
        {leafBox && <text x={x} y={y + 5} textAnchor="middle" fontSize={13} fontWeight={600} fontFamily="ui-monospace, monospace" fill={COL.text}>{fmtV(s.value)}</text>}
        {s.pruned && <g stroke={COL.pruned} strokeWidth={mode === "dense" ? 1.2 : 2.2} strokeLinecap="round">
          <line x1={x - r * 0.75} y1={y - r * 0.75} x2={x + r * 0.75} y2={y + r * 0.75} />
          <line x1={x + r * 0.75} y1={y - r * 0.75} x2={x - r * 0.75} y2={y + r * 0.75} />
        </g>}
      </g>,
    );
    if (!s.leaf && mode !== "dense") {
      const prunedKids = shape.children[n.id].filter((c) => f.st[c].pruned).length;
      if (prunedKids && !s.pruned)
        marks.push(<text key={`pk${n.id}`} x={x} y={y - r * 1.4 - 6} textAnchor="middle" fontSize={fs(12)} fontWeight={700} fill={COL.pruned}>✂ {prunedKids}{mode === "full" ? " pruned" : ""}</text>);
    }
    if (mode === "full" && !s.leaf) {
      if (alg !== "mcts" && s.value != null && !s.pruned)
        marks.push(<text key={`v${n.id}`} x={x} y={y + r + 18} textAnchor="middle" fontSize={13.5} fontWeight={700} fontFamily="ui-monospace, monospace" fill={base}>{s.bound}{fmtV(s.value)}</text>);
      if (alg === "mcts" && s.N > 0)
        marks.push(<text key={`v${n.id}`} x={x} y={y + r + 18} textAnchor="middle" fontSize={11.5} fontFamily="ui-monospace, monospace" fill={base}>N {s.N} · Q {(s.W / s.N).toFixed(2)}</text>);
      if (alg === "alphabeta" && s.seen && !s.pruned && (f.active === n.id || !s.done))
        marks.push(<text key={`ab${n.id}`} x={x + r * 1.5 + 6} y={y - 4} fontSize={11} fontFamily="ui-monospace, monospace" fill={COL.active}><tspan x={x + r * 1.5 + 6}>α {fmtV(s.alpha, "-")}</tspan><tspan x={x + r * 1.5 + 6} dy={13}>β {fmtV(s.beta, "+")}</tspan></text>);
    }
    if (alg === "mcts" && mode === "full" && f.uct.has(n.id))
      marks.push(<text key={`u${n.id}`} x={x + r * 1.5 + 5} y={y - r} fontSize={11} fontFamily="ui-monospace, monospace" fill={COL.active}>UCT {f.uct.get(n.id)!.toFixed(2)}</text>);
  }

  // MCTS rollout: the simulated moves below the newest node (they are never added to the tree)
  if (alg === "mcts" && f.rollout && trace.nodes[f.rollout.from]) {
    const ro = f.rollout, x0 = X(ro.from), y0 = Y(ro.from);
    const step = Math.max(gx * 0.55, mode === "full" ? 46 : 22);
    let px = x0, py = y0;
    ro.moves.forEach((m, k) => {
      const nx = x0 + step * (k + 1), ny = y0 + gy * (k + 1);
      overlay.push(<line key={`rl${k}`} x1={px} y1={py + r} x2={nx} y2={ny - r} stroke={COL.rollout} strokeWidth={mode === "dense" ? 1.6 : 2.6} strokeDasharray="5 4" />);
      overlay.push(<polygon key={`rn${k}`} points={tri(nx, ny, m.player !== "MAX", r * 0.8)} fill={COL.rollout + "33"} stroke={COL.rollout} strokeWidth={1.6} strokeDasharray="3 2" />);
      if (mode !== "dense")
        overlay.push(<text key={`rt${k}`} x={(px + nx) / 2 + 8} y={(py + ny) / 2} fontSize={fs(11)} fill={COL.rollout}>{m.player} {SHORT_KIND[m.kind] ?? m.kind}</text>);
      px = nx; py = ny;
    });
    const bx = px + (ro.moves.length ? 0 : r * 1.6 + 8), by = py + (ro.moves.length ? r + 10 : -12);
    overlay.push(
      <g key="rbox">
        <rect x={bx - (ro.moves.length ? 52 : 0)} y={by} width={104} height={fs(38)} rx={6} fill="#1c1404" stroke={COL.rollout} strokeWidth={1.6} />
        <text x={bx - (ro.moves.length ? 52 : 0) + 52} y={by + fs(15)} textAnchor="middle" fontSize={fs(12)} fontWeight={700} fontFamily="ui-monospace, monospace" fill={COL.rollout}>U {fmtV(ro.u)}</text>
        <text x={bx - (ro.moves.length ? 52 : 0) + 52} y={by + fs(31)} textAnchor="middle" fontSize={fs(11.5)} fontFamily="ui-monospace, monospace" fill={COL.rollout}>reward r {ro.r.toFixed(2)}</text>
      </g>,
    );
  }

  const plyLabels = Array.from({ length: plies + 1 }, (_, d) => (
    <g key={`p${d}`}>
      <line x1={0} x2={W} y1={top + d * gy} y2={top + d * gy} stroke={COL.ghost} strokeWidth={0.6} strokeDasharray="2 6" />
      <text x={10} y={top + d * gy - 6} fontSize={12} fontWeight={600} fontFamily="ui-monospace, monospace" fill={COL.muted}>ply {d} · {d % 2 === 0 ? "MAX" : "MIN"}</text>
    </g>
  ));

  const counters: [string, string | number][] = alg === "mcts"
    ? [["Iteration", f.iter], ["Nodes in tree", f.st.filter((s) => s.seen).length], ["Rollout moves", f.simSteps], ["Root visits", f.st[0]?.N ?? 0]]
    : [["Nodes visited", f.visited], ["Leaf evaluations", f.leaves], ["Branches pruned", alg === "alphabeta" ? f.pruned : "0 (none)"], ["Tree nodes", trace.nodes.length]];

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => { setPlaying(false); setStep(0); }} disabled={step === 0} aria-label="First step">⏮</Button>
        <Button onClick={() => { setPlaying(false); setStep((s) => Math.max(0, s - 1)); }} disabled={step === 0} aria-label="Previous step">◀</Button>
        <Button variant="primary" onClick={() => { if (step >= total) setStep(0); setPlaying((p) => !p); }}>{playing ? "❚❚ Pause" : step >= total ? "↺ Replay" : "▶ Play"}</Button>
        <Button onClick={() => { setPlaying(false); setStep((s) => Math.min(total, s + 1)); }} disabled={step >= total} aria-label="Next step">▶</Button>
        <Button onClick={() => { setPlaying(false); setStep(total); }} disabled={step >= total} aria-label="Last step">⏭</Button>
        <input type="range" min={0} max={total} value={step} aria-label="Step"
          onChange={(e) => { setPlaying(false); setStep(Number(e.target.value)); }} className="min-w-[10rem] flex-1 accent-sky-400" />
        <span className="tabular w-28 text-right text-xs text-ink-300">step {step} / {total}</span>
        <Select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Speed">
          {SPEEDS.map((s, i) => <option key={s.label} value={i}>{s.label}</option>)}
        </Select>
        <Select value={zoom} onChange={(e) => setZoom(Number(e.target.value))} aria-label="Zoom">
          {ZOOMS.map((v, i) => <option key={v} value={i}>Zoom {Math.round(v * 100)} %</option>)}
        </Select>
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_auto]">
        <div className="rounded-lg border border-ink-700 bg-ink-850 p-3">
          <span className="rounded px-2 py-0.5 text-xs font-bold tracking-wide text-ink-950" style={{ background: A3_COLOR[alg] }}>{f.phase}</span>
          <p className="mt-2 text-[15px] leading-snug text-ink-100">{f.msg}</p>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
          {counters.map(([k, v]) => (
            <div key={k} className="min-w-[7.5rem] rounded-md bg-ink-800 px-3 py-2">
              <div className={cx("tabular text-lg font-semibold", k === "Branches pruned" && alg === "alphabeta" ? "text-red-400" : "text-ink-100")}>{v}</div>
              <div className="text-[11px] text-ink-400">{k}</div>
            </div>
          ))}
        </div>
      </div>

      <div ref={box} className="overflow-auto rounded-lg border border-ink-700 bg-ink-950/70" style={{ maxHeight: "85vh" }}>
        <svg width={W * z} height={H * z} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${A3_LABEL[alg]} search tree`}>
          {plyLabels}{edges}{overlay}{marks}
        </svg>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-xs text-ink-300">
        <span><b style={{ color: COL.max }}>▲</b> MAX (coordinator)</span>
        <span><b style={{ color: COL.min }}>▼</b> MIN (disruption agent)</span>
        <span><b style={{ color: COL.active }}>━</b> current step / selection path</span>
        <span><b style={{ color: COL.pv }}>━</b> chosen path</span>
        <span><b style={{ color: COL.pruned }}>┅ ✂ ✕</b> pruned branch (never searched)</span>
        {alg === "mcts" && <span><b style={{ color: COL.rollout }}>┅</b> rollout (simulated, not stored in the tree)</span>}
        <span><b style={{ color: COL.ghost }}>▲</b> not reached yet</span>
      </div>
      <div className="flex flex-col gap-0.5 text-[11px] text-ink-400">
        <span className={trace.consistent ? "text-emerald-300" : "text-amber-300"}>
          {trace.consistent ? "✓ Traced replay chose the same action and value as the measured run." : "⚠ Traced replay differs from the measured run."}
        </span>
        {trace.truncated && <span className="text-amber-300">Tree recording stopped at {trace.nodes.length.toLocaleString()} nodes. Use a smaller depth to see the whole tree.</span>}
        {mode !== "full" && <span>{L.toLocaleString()} leaves: drawn compact. Hover a node for its action and value, zoom in, or use depth 2–3 for a fully labelled tree.</span>}
      </div>
    </div>
  );
}
