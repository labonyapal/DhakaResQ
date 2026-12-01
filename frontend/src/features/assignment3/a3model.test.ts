import { describe, expect, it } from "vitest";
import type { EpisodeResult } from "../../types/a3";
import { categorize, replayAt } from "./a3model";

const cond = (c = 10, w = 0, d = 0, s = 90, blocked = false) => ({ congestion: c, waterlogging: w, damage: d, safety: s, blocked });

describe("road categories", () => {
  it("classifies by the documented thresholds with blockage first", () => {
    expect(categorize(cond())).toBe("normal");
    expect(categorize(cond(70))).toBe("congested");
    expect(categorize(cond(70, 60))).toBe("waterlogged");
    expect(categorize(cond(10, 0, 55))).toBe("damaged");
    expect(categorize(cond(10, 0, 0, 30))).toBe("unsafe");
    expect(categorize(cond(90, 90, 90, 5, true))).toBe("blocked");
  });
});

describe("episode replay", () => {
  const rec = (edge: number, aC: number, rC: number) => ({
    edge, name: "x", class: "primary", length_m: 100, actual: cond(aC), reported: cond(rC),
    misreported: aC !== rC ? ["congestion"] : [], actual_cost: 1, reported_cost: 1, actual_breakdown: {},
  });
  const ep = {
    source_latlon: [23.7, 90.4], target_latlon: [23.8, 90.5],
    turns: [
      { player: "MAX", kind: "select_route", leg_coords: [[23.7, 90.4], [23.71, 90.41]], planned_route_coords: [[23.7, 90.4], [23.71, 90.41], [23.8, 90.5]],
        alternatives: [{ coords: [[23.7, 90.4], [23.72, 90.4]] }], position_after_latlon: [23.71, 90.41], overrides_after: [] },
      { player: "MIN", kind: "false_congestion", edge_coords: [[[23.72, 90.42], [23.73, 90.43]]], misleading: true, overrides_after: [rec(5, 80, 20)] },
    ],
  } as unknown as EpisodeResult;

  it("starts at the source with no overrides", () => {
    const r = replayAt(ep, 0);
    expect(r.position).toEqual([23.7, 90.4]);
    expect(r.overrides.size).toBe(0);
    expect(r.driven).toHaveLength(0);
  });

  it("moves the vehicle on MAX turns and keeps actual vs reported after MIN turns", () => {
    const r1 = replayAt(ep, 1);
    expect(r1.position).toEqual([23.71, 90.41]);
    expect(r1.plan).toEqual([[23.71, 90.41], [23.8, 90.5]]);
    const r2 = replayAt(ep, 2);
    const o = r2.overrides.get(5)!;
    expect(o.actual.congestion).toBe(80);
    expect(o.reported.congestion).toBe(20);
    expect(r2.disrupted[0].misleading).toBe(true);
  });
});
