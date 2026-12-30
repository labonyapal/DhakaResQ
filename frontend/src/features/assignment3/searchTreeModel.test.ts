import { describe, expect, it } from "vitest";
import type { SearchTrace, TraceNode } from "../../types/a3";
import { layoutTree, replay } from "./searchTreeModel";

// Depth-2 Alpha-Beta trace in the backend format (report example: −38 | ≤ −40 cut | −35).
const N = (id: number, parent: number | null, ply: number, player: "MAX" | "MIN", kind: string | null): TraceNode =>
  ({ id, parent, ply, player, key: kind ? `${player === "MIN" ? "MAX" : "MIN"}:${kind}:e${id}` : null, kind });
const nodes: TraceNode[] = [
  N(0, null, 0, "MAX", null),
  N(1, 0, 1, "MIN", "select_route"), N(2, 1, 2, "MAX", "block_road"), N(3, 1, 2, "MAX", "no_disruption"),
  N(4, 0, 1, "MIN", "alternative"), N(5, 4, 2, "MAX", "block_road"), N(6, 4, 2, "MAX", "no_disruption"),
];
const trace: SearchTrace = {
  nodes, truncated: false, consistent: true,
  events: [
    ["visit", 0, null, null],
    ["visit", 1, null, null], ["visit", 2, null, null], ["leaf", 2, -38], ["backup", 1, -38, 2], ["beta", 1, -38, -38],
    ["visit", 3, null, -38], ["leaf", 3, -31], ["backup", 1, -38, 3], ["beta", 1, -38, -38], ["done", 1, -38],
    ["backup", 0, -38, 1], ["alpha", 0, -38, -38],
    ["visit", 4, -38, null], ["visit", 5, -38, null], ["leaf", 5, -40], ["backup", 4, -40, 5], ["cut", 4, -40, [6]],
    ["backup", 0, -38, 4], ["decide", 0, 1, -38],
  ],
};

describe("search tree replay", () => {
  const shape = layoutTree(nodes);

  it("lays leaves out left to right with parents centred", () => {
    expect(shape.leafCount).toBe(4);
    expect(shape.x[2]).toBe(0);
    expect(shape.x[1]).toBe(0.5);
    expect(shape.maxPly).toBe(2);
  });

  it("starts empty and counts visits, leaves and pruning as it replays", () => {
    const f0 = replay(trace, "alphabeta", shape, 0);
    expect(f0.st.every((s) => !s.seen)).toBe(true);
    const fEnd = replay(trace, "alphabeta", shape, trace.events.length);
    expect(fEnd.visited).toBe(6);
    expect(fEnd.leaves).toBe(3);
    expect(fEnd.pruned).toBe(1);
    expect(fEnd.st[6].pruned).toBe(true);
    expect(fEnd.st[4].bound).toBe("≤");
    expect(fEnd.pv).toEqual([0, 1, 2]);
    expect(fEnd.phase).toBe("Decision");
  });

  it("shows the cut-off step with its alpha", () => {
    const f = replay(trace, "alphabeta", shape, 18);
    expect(f.phase).toBe("Cut-off");
    expect(f.active).toBe(4);
    expect(f.msg).toContain("≤ α = −38");
    expect(f.lastCut).toEqual([6]); // highlighted only on the cut-off step
    expect(replay(trace, "alphabeta", shape, 19).lastCut).toEqual([]);
  });

  it("replays MCTS statistics with r for MAX moves and 1 − r for MIN moves", () => {
    const mcts: SearchTrace = {
      nodes: [N(0, null, 0, "MAX", null), N(1, 0, 1, "MIN", "select_route")], truncated: false, consistent: true,
      events: [["select", [0]], ["expand", 1], ["sim", 3, -30, 0.8, [["MIN", "block_road"], ["MAX", "continue"], ["MIN", "no_disruption"]]], ["back", [0, 1], -30, 0.8], ["decide", 0, 1, -30]],
    };
    const f = replay(mcts, "mcts", layoutTree(mcts.nodes), mcts.events.length);
    expect(f.iter).toBe(1);
    expect(f.st[1].N).toBe(1);
    expect(f.st[1].W).toBeCloseTo(0.8); // move into node 1 was made by MAX
    expect(f.st[0].W).toBeCloseTo(0.2); // root: no mover, 1 − r (as in mcts.py)
    expect(f.pv).toEqual([0, 1]);
    const atSim = replay(mcts, "mcts", layoutTree(mcts.nodes), 3);
    expect(atSim.rollout?.from).toBe(1);
    expect(atSim.rollout?.moves.map((m) => m.kind)).toEqual(["block_road", "continue", "no_disruption"]);
    expect(atSim.msg).toContain("MIN Block → MAX Continue → MIN None");
    expect(f.rollout).toBeNull(); // cleared at the decision
  });
});
