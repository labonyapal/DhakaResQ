import type { A3Algorithm, SearchTrace, TraceNode } from "../../types/a3";
import { KIND_LABEL } from "./a3model";

/** Short edge labels for the drawn tree (full label + edge id are in the node tooltip). */
export const SHORT_KIND: Record<string, string> = {
  select_route: "Route", continue: "Continue", alternative: "Alt road", reroute: "Reroute",
  reach_destination: "Reach", increase_congestion: "+Cong", increase_waterlogging: "+Water",
  decrease_waterlogging: "−Water", block_road: "Block", false_congestion: "Lie: cong",
  false_waterlogging: "Lie: water", false_safety: "Lie: safety", no_disruption: "None",
};

export function nodeLabel(n: TraceNode, short = false): string {
  if (!n.kind) return "root";
  const base = short ? (SHORT_KIND[n.kind] ?? n.kind) : (KIND_LABEL[n.kind] ?? n.kind);
  if (short) return base;
  const edge = n.key?.split(":").pop();
  return edge && edge.startsWith("e") ? `${base} (${edge})` : base;
}

export interface NodeState {
  seen: boolean; done: boolean; pruned: boolean; leaf: boolean;
  value: number | null; bound: "" | "≤" | "≥";
  alpha: number | null; beta: number | null;
  N: number; W: number;
}

export interface Frame {
  st: NodeState[];
  active: number | null;
  path: number[];
  pv: number[];
  uct: Map<number, number>;
  phase: string;
  msg: string;
  visited: number; leaves: number; pruned: number;
  iter: number; simSteps: number;
  /** MCTS rollout of the current iteration (drawn below the expanded node; not part of the tree). */
  rollout: { from: number; moves: { player: string; kind: string }[]; u: number | null; r: number } | null;
  /** Children cut off by the most recent cut-off (highlighted at that step). */
  lastCut: number[];
}

export interface TreeShape {
  children: number[][];
  x: number[];
  leafCount: number;
  maxPly: number;
}

/** Leaves in DFS order get x = 0, 1, 2, …; an inner node sits above the middle of its children. */
export function layoutTree(nodes: TraceNode[]): TreeShape {
  const children: number[][] = nodes.map(() => []);
  for (const n of nodes) if (n.parent != null && children[n.parent]) children[n.parent].push(n.id);
  const x = new Array<number>(nodes.length).fill(0);
  let next = 0, maxPly = 0;
  const visit = (id: number) => {
    maxPly = Math.max(maxPly, nodes[id].ply);
    const ch = children[id];
    if (!ch.length) { x[id] = next++; return; }
    ch.forEach(visit);
    x[id] = (x[ch[0]] + x[ch[ch.length - 1]]) / 2;
  };
  if (nodes.length) visit(0);
  return { children, x, leafCount: Math.max(1, next), maxPly };
}

export const fmtV = (v: number | null | undefined, inf: "+" | "-" = "-"): string => {
  if (v == null) return inf === "+" ? "+∞" : "−∞";
  const a = Math.abs(v);
  return (v < 0 ? "−" : "") + (Number.isInteger(a) ? String(a) : a.toFixed(2));
};

const num = (v: unknown) => (typeof v === "number" ? v : null);

/** Replays the first `upto` trace events and returns what the tree looks like at that moment. */
export function replay(trace: SearchTrace, alg: A3Algorithm, shape: TreeShape, upto: number, C = 0.7): Frame {
  const nodes = trace.nodes;
  const st: NodeState[] = nodes.map(() => ({
    seen: false, done: false, pruned: false, leaf: false, value: null, bound: "",
    alpha: null, beta: null, N: 0, W: 0,
  }));
  const f: Frame = { st, active: null, path: [], pv: [], uct: new Map(), phase: "Start", msg: "", visited: 0, leaves: 0, pruned: 0, iter: 0, simSteps: 0, rollout: null, lastCut: [] };
  f.msg = alg === "mcts"
    ? "The tree holds only the root. Every iteration runs Selection → Expansion → Simulation → Backpropagation, always starting at the root."
    : alg === "alphabeta"
      ? "Depth-first search from the root with window [α = −∞, β = +∞]. Branches that cannot change the decision are cut."
      : "Depth-first search from the root. Minimax visits every node down to the depth limit; nothing is pruned.";
  const who = (id: number) => `${nodes[id].player} node “${nodeLabel(nodes[id])}” (ply ${nodes[id].ply})`;
  const n = Math.min(upto, trace.events.length);

  for (let i = 0; i < n; i++) {
    const e = trace.events[i];
    const type = e[0];
    const id = num(e[1]);
    f.lastCut = [];
    switch (type) {
      case "visit": {
        if (id == null) break;
        st[id].seen = true; st[id].alpha = num(e[2]); st[id].beta = num(e[3]);
        f.active = id; f.visited++; f.phase = "Visit";
        f.msg = `Visit ${who(id)}` + (alg === "alphabeta" ? `, window [α ${fmtV(st[id].alpha, "-")}, β ${fmtV(st[id].beta, "+")}]` : "") + ".";
        break;
      }
      case "leaf": {
        if (id == null) break;
        st[id].leaf = true; st[id].done = true; st[id].value = num(e[2]);
        f.active = id; f.leaves++; f.phase = "Leaf";
        f.msg = `Depth limit or terminal state at ply ${nodes[id].ply}: evaluate() gives U = ${fmtV(st[id].value)}.`;
        break;
      }
      case "backup": {
        if (id == null) break;
        const cid = num(e[3]);
        st[id].value = num(e[2]); f.active = id; f.phase = "Back up";
        const op = nodes[id].player === "MAX" ? "max" : "min";
        f.msg = `${who(id)}: child returned ${fmtV(cid != null ? st[cid].value : null)}, ${op} so far = ${fmtV(st[id].value)}.`;
        break;
      }
      case "alpha": case "beta": {
        if (id == null) break;
        if (type === "alpha") st[id].alpha = num(e[3]); else st[id].beta = num(e[3]);
        f.active = id; f.phase = type === "alpha" ? "α update" : "β update";
        f.msg = type === "alpha"
          ? `MAX can now guarantee ${fmtV(st[id].alpha)}: α = ${fmtV(st[id].alpha)}.`
          : `MIN can now hold MAX to ${fmtV(st[id].beta)}: β = ${fmtV(st[id].beta)}.`;
        break;
      }
      case "cut": {
        if (id == null) break;
        const pruned = (Array.isArray(e[3]) ? e[3] : []).filter((c): c is number => typeof c === "number");
        pruned.forEach((c) => { st[c].pruned = true; });
        f.lastCut = pruned;
        st[id].value = num(e[2]); st[id].bound = nodes[id].player === "MAX" ? "≥" : "≤";
        f.pruned += pruned.length; f.active = id; f.phase = "Cut-off";
        f.msg = nodes[id].player === "MAX"
          ? `Cut-off at ${who(id)}: v = ${fmtV(st[id].value)} ≥ β = ${fmtV(st[id].beta, "+")}. MIN above will never allow this, so ${pruned.length} remaining child${pruned.length === 1 ? " is" : "ren are"} pruned.`
          : `Cut-off at ${who(id)}: v = ${fmtV(st[id].value)} ≤ α = ${fmtV(st[id].alpha)}. MAX already has a better option, so ${pruned.length} remaining repl${pruned.length === 1 ? "y is" : "ies are"} pruned.`;
        st[id].done = true;
        break;
      }
      case "done": {
        if (id == null) break;
        st[id].done = true; st[id].value = num(e[2]); f.active = id; f.phase = "Done";
        f.msg = `${who(id)} finished with value ${fmtV(st[id].value)}.`;
        break;
      }
      case "select": {
        const path = (Array.isArray(e[1]) ? e[1] : []).filter((c): c is number => typeof c === "number");
        f.iter++; f.path = path; f.active = path[path.length - 1] ?? null; f.phase = "1 · Selection"; f.rollout = null;
        f.uct = new Map();
        for (const p of path) {
          const lnN = Math.log(Math.max(1, st[p].N));
          for (const c of shape.children[p]) if (st[c].N > 0) f.uct.set(c, st[c].W / st[c].N + C * Math.sqrt(lnN / st[c].N));
        }
        path.forEach((p) => { st[p].seen = true; });
        f.msg = path.length > 1
          ? `Iteration ${f.iter}: from the root, follow the child with the highest UCT = Q̄ + C·√(ln N / n): ${path.slice(1).map((p) => nodeLabel(nodes[p], true)).join(" → ")}.`
          : `Iteration ${f.iter}: the root still has untried actions, so selection stops at the root.`;
        break;
      }
      case "expand": {
        if (id == null) break;
        st[id].seen = true; f.path = [...f.path, id]; f.active = id; f.phase = "2 · Expansion";
        f.msg = `One untried action becomes a new tree node: ${who(id)}.`;
        break;
      }
      case "sim": {
        const steps = num(e[1]) ?? 0;
        const moves = (Array.isArray(e[4]) ? e[4] : []).map((m) => Array.isArray(m) ? { player: String(m[0]), kind: String(m[1]) } : { player: "", kind: "" });
        f.simSteps += steps; f.phase = "3 · Simulation";
        if (f.active != null) f.rollout = { from: f.active, moves, u: num(e[2]), r: num(e[3]) ?? 0 };
        f.msg = `${steps ? `Rollout of ${steps} move${steps === 1 ? "" : "s"} (MAX 75 % best road, MIN random): ${moves.map((m) => `${m.player} ${SHORT_KIND[m.kind] ?? m.kind}`).join(" → ")}. These states are not stored in the tree` : "Already at the depth limit, no rollout moves"}: U = ${fmtV(num(e[2]))}, reward r = ${(num(e[3]) ?? 0).toFixed(2)}.`;
        break;
      }
      case "back": {
        const path = (Array.isArray(e[1]) ? e[1] : []).filter((c): c is number => typeof c === "number");
        const r = num(e[3]) ?? 0;
        for (const p of path) {
          const par = nodes[p].parent;
          st[p].N++;
          st[p].W += par != null && nodes[par].player === "MAX" ? r : 1 - r;
        }
        f.path = path; f.phase = "4 · Backpropagation";
        f.msg = `N + 1 on ${path.length} node${path.length === 1 ? "" : "s"}. Moves made by MAX add r = ${r.toFixed(2)}, moves made by MIN add 1 − r = ${(1 - r).toFixed(2)}.`;
        break;
      }
      case "decide": {
        const cid = num(e[2]);
        f.active = null; f.phase = "Decision"; f.path = []; f.uct = new Map(); f.rollout = null;
        if (cid == null || id == null) break;
        f.pv = [id, cid];
        if (alg !== "mcts") {
          let cur = cid;
          for (;;) {
            const v = st[cur].value;
            const nx = shape.children[cur].find((c) => st[c].done && !st[c].pruned && !st[c].bound && st[c].value === v);
            if (nx == null) break;
            f.pv.push(nx); cur = nx;
          }
          st[id].value = num(e[3]); st[id].done = true;
          f.msg = `Root value ${fmtV(num(e[3]))}: MAX takes “${nodeLabel(nodes[cid])}”. The green path is the principal variation (best play by both sides).`;
        } else {
          f.msg = `Most-visited root child “${nodeLabel(nodes[cid])}” (N = ${st[cid].N}) is MAX's move. Its mean utility ${fmtV(num(e[3]))} is the reported value.`;
        }
        break;
      }
    }
  }
  return f;
}
