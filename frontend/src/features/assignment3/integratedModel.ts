// Pure helpers for the Integrated Emergency Simulation map / replay (no React, no Leaflet).
import type { EpisodeResult, LatLng, MaxTurn, MinTurn } from "../../types/a3";
import { KIND_LABEL } from "./a3model";

export const PHYSICAL_KINDS = new Set(["block_road", "increase_congestion", "increase_waterlogging", "decrease_waterlogging"]);

/** Colour of a MIN disruption marker: closures red, other physical changes orange, lies pink. */
export function disruptionColor(kind: string, misleading: boolean): string {
  if (kind === "block_road") return "#ef4444";
  if (misleading || !PHYSICAL_KINDS.has(kind)) return "#e879f9";
  return "#fb923c";
}

export interface DisruptionMark {
  n: number; // 1-based number of the disruption in this episode (D1, D2, ...)
  step: number; // replay step at which it has happened (index in turns + 1)
  turn: number;
  kind: string;
  label: string;
  variant: string | null;
  road: string;
  stretchM: number | null;
  point: LatLng; // where to put the marker: middle of the first disrupted segment
  coords: LatLng[][];
  misleading: boolean;
  physical: boolean;
  color: string;
  turnData: MinTurn;
}

export interface ReroutePoint {
  step: number;
  turn: number;
  kind: string;
  point: LatLng; // where the vehicle was when it changed route
}

/** Middle point of the first polyline (the targeted road segment). */
export function midpoint(coords: LatLng[][] | undefined): LatLng | null {
  const line = coords?.find((c) => c.length > 0);
  if (!line) return null;
  return line[Math.floor((line.length - 1) / 2)];
}

/** Every non-trivial MIN action of the episode, in order, with its map position. */
export function disruptionMarks(ep: EpisodeResult): DisruptionMark[] {
  const out: DisruptionMark[] = [];
  ep.turns.forEach((t, i) => {
    if (t.player !== "MIN" || t.kind === "no_disruption") return;
    const point = midpoint(t.edge_coords);
    if (!point) return;
    const misleading = !!t.misleading;
    out.push({
      n: out.length + 1, step: i + 1, turn: t.turn, kind: t.kind,
      label: KIND_LABEL[t.kind] ?? t.label ?? t.kind, variant: t.variant ?? null,
      road: t.edge_name ?? "(unnamed road)", stretchM: t.stretch_m ?? null, point,
      coords: t.edge_coords ?? [], misleading, physical: PHYSICAL_KINDS.has(t.kind),
      color: disruptionColor(t.kind, misleading), turnData: t,
    });
  });
  return out;
}

/** Positions where the coordinator deviated from its plan (reroute / alternative road). */
export function reroutePoints(ep: EpisodeResult): ReroutePoint[] {
  const out: ReroutePoint[] = [];
  let pos: LatLng = ep.source_latlon;
  ep.turns.forEach((t, i) => {
    if (t.player !== "MAX") return;
    if (t.kind === "reroute" || t.kind === "alternative") out.push({ step: i + 1, turn: t.turn, kind: t.kind, point: pos });
    pos = (t as MaxTurn).position_after_latlon ?? pos;
  });
  return out;
}

/** One-line description of the replay position. */
export function stepCaption(ep: EpisodeResult, step: number): string {
  if (step <= 0) return "Initial state – vehicle at its base, nothing disrupted yet";
  const t = ep.turns[step - 1];
  if (t.player === "MAX") return `Turn ${t.turn} · Coordinator (MAX): ${KIND_LABEL[t.kind] ?? t.kind}, drove ${t.leg_km?.toFixed(2) ?? "?"} km`;
  if (t.kind === "no_disruption") return `Turn ${t.turn} · Disruption Agent (MIN): no disruption`;
  return `Turn ${t.turn} · Disruption Agent (MIN): ${KIND_LABEL[t.kind] ?? t.kind}${t.variant ? ` (${t.variant === "over" ? "overstated" : "understated"})` : ""} on ${t.edge_name ?? "a road"}`;
}

export const fmtLatLng = (p: LatLng | null | undefined) => (p ? `${p[0].toFixed(5)}, ${p[1].toFixed(5)}` : "—");
