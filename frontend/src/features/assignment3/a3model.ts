// Pure helpers for Assignment 3 views (no React): labels, colours, road categories, replay state.
import type { A3Algorithm, CondDict, EdgeRecord, EpisodeResult, LatLng, MaxTurn, MinTurn, RoadEdge } from "../../types/a3";

export const A3_ALGOS: A3Algorithm[] = ["minimax", "alphabeta", "mcts"];
export const A3_LABEL: Record<A3Algorithm, string> = { minimax: "Minimax", alphabeta: "Alpha-Beta", mcts: "MCTS" };
// Fixed categorical order, validated for colour-vision deficiency on the dark surface.
export const A3_COLOR: Record<A3Algorithm, string> = { minimax: "#3987e5", alphabeta: "#d95926", mcts: "#199e70" };

export type RoadCategory = "blocked" | "waterlogged" | "congested" | "damaged" | "unsafe" | "normal";
export const ROAD_CATEGORIES: RoadCategory[] = ["normal", "congested", "waterlogged", "damaged", "unsafe", "blocked"];
export const ROAD_STYLE: Record<RoadCategory, { color: string; label: string; rule: string }> = {
  normal: { color: "#56657c", label: "Normal", rule: "no attribute above its threshold" },
  congested: { color: "#f59e0b", label: "Congested", rule: "congestion ≥ 60" },
  waterlogged: { color: "#22d3ee", label: "Waterlogged", rule: "waterlogging ≥ 50" },
  damaged: { color: "#a78bfa", label: "Damaged", rule: "damage ≥ 50" },
  unsafe: { color: "#fb7185", label: "Low safety", rule: "safety < 40" },
  blocked: { color: "#ef4444", label: "Blocked", rule: "closed – not traversable" },
};
export const OVERLAY = {
  selected: "#60a5fa",
  alternative: "#cbd5e1",
  baseline: "#22c55e",
  driven: "#f8fafc",
  disrupted: "#fb923c",
  misreported: "#f0abfc",
  initial: "#93c5fd",
};

/** One category per segment, in priority order (blocked first). */
export function categorize(c: Pick<CondDict, "congestion" | "waterlogging" | "damage" | "safety" | "blocked">): RoadCategory {
  if (c.blocked) return "blocked";
  if (c.waterlogging >= 50) return "waterlogged";
  if (c.congestion >= 60) return "congested";
  if (c.damage >= 50) return "damaged";
  if (c.safety < 40) return "unsafe";
  return "normal";
}

export function baseCond(e: RoadEdge): CondDict {
  return { congestion: e.c, waterlogging: e.w, damage: e.d, safety: e.s, blocked: false };
}

export const KIND_LABEL: Record<string, string> = {
  select_route: "Select initial route",
  continue: "Continue on route",
  alternative: "Take alternative road",
  reroute: "Reroute after disruption",
  reach_destination: "Reach destination",
  increase_congestion: "Increase congestion",
  increase_waterlogging: "Increase waterlogging",
  decrease_waterlogging: "Decrease waterlogging",
  block_road: "Block a road",
  false_congestion: "False congestion info",
  false_waterlogging: "False waterlogging info",
  false_safety: "False safety info",
  no_disruption: "No disruption",
};

export const TERMINATION_LABEL: Record<string, string> = {
  destination: "Destination reached",
  no_route: "No feasible route remained",
  turn_limit: "Turn limit reached",
};

export interface ReplayState {
  step: number;
  position: LatLng;
  driven: LatLng[][];
  plan: LatLng[] | null;
  alternatives: LatLng[][];
  disrupted: { coords: LatLng[][]; misleading: boolean; label: string }[];
  overrides: Map<number, EdgeRecord>;
  lastMax: MaxTurn | null;
  lastMin: MinTurn | null;
}

/** Game state after the first `step` turns of an episode (0 = initial state). */
export function replayAt(ep: EpisodeResult, step: number): ReplayState {
  const turns = ep.turns.slice(0, Math.max(0, Math.min(step, ep.turns.length)));
  let position: LatLng = ep.source_latlon;
  const driven: LatLng[][] = [];
  const disrupted: ReplayState["disrupted"] = [];
  let lastMax: MaxTurn | null = null;
  let lastMin: MinTurn | null = null;
  let overrides: EdgeRecord[] = [];
  for (const t of turns) {
    if (t.player === "MAX") {
      lastMax = t;
      driven.push(t.leg_coords);
      position = t.position_after_latlon;
    } else {
      lastMin = t;
      if (t.edge_coords && t.kind !== "no_disruption") {
        disrupted.push({ coords: t.edge_coords, misleading: !!t.misleading, label: KIND_LABEL[t.kind] ?? t.kind });
      }
    }
    overrides = t.overrides_after ?? overrides;
  }
  // after a MAX move show the plan it committed to; after MIN's move the plan still stands
  const plan = lastMax ? remainingPlan(lastMax) : ep.turns.length && ep.turns[0].player === "MAX" ? (ep.turns[0] as MaxTurn).planned_route_coords : null;
  const alternatives = lastMax ? lastMax.alternatives.map((a) => a.coords) : ep.turns.length && ep.turns[0].player === "MAX" ? (ep.turns[0] as MaxTurn).alternatives.map((a) => a.coords) : [];
  return {
    step: turns.length, position, driven, plan, alternatives, disrupted,
    overrides: new Map(overrides.map((o) => [o.edge, o])), lastMax, lastMin,
  };
}

function remainingPlan(t: MaxTurn): LatLng[] {
  // planned route starts where the leg started; drop the part already driven by the leg
  const n = Math.max(0, t.leg_coords.length - 1);
  return t.planned_route_coords.slice(n);
}

/** Squared distance (in degrees², lon scaled) from a point to a polyline. */
export function distToPolyline(p: LatLng, line: LatLng[]): number {
  const k = Math.cos((p[0] * Math.PI) / 180);
  let best = Infinity;
  for (let i = 0; i + 1 < line.length; i++) {
    const ax = line[i][1] * k, ay = line[i][0], bx = line[i + 1][1] * k, by = line[i + 1][0];
    const px = p[1] * k, py = p[0];
    const dx = bx - ax, dy = by - ay;
    const len = dx * dx + dy * dy;
    const t = len > 0 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len)) : 0;
    const qx = ax + t * dx, qy = ay + t * dy;
    best = Math.min(best, (px - qx) ** 2 + (py - qy) ** 2);
  }
  return best;
}

export const n2 = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : v.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
