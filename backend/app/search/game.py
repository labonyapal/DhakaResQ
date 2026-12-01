"""Two-player, alternating-turn adversarial routing game.

Players
    MAX = Emergency Coordinator (ambulance / fire vehicle) – maximises CoordinatorUtility
    MIN = Disruption Agent                                  – minimises it

State (``GameState``)
    vehicle position, previous vertex, fixed source & destination (in the game), path driven so
    far, cost driven so far (estimated from REPORTED info at decision time *and* ACTUAL), the
    ACTUAL and REPORTED override layers (copy-on-write dicts), the coordinator's current plan,
    player to move, ply, MAX-turn count, remaining disruption budget / blocks, last action.

MAX actions (``MaxAction``)
    At the current intersection MAX chooses one *connected outgoing road segment* (at most
    ``max_branch`` options, ordered by estimated cost-to-go, U-turns excluded unless forced).
    The vehicle then drives one leg (≥ ``leg_m`` metres, or to the destination) along the
    cheapest REPORTED route that starts with that segment. Labels: ``select_route`` (first
    move), ``continue`` (same next segment as the current plan), ``reroute`` (best option
    deviates from the plan after a disruption), ``alternative`` (any other option),
    ``reach_destination`` (the leg ends at the destination).

MIN actions (``MinAction``)
    The scenario's allowed disruption kinds applied to targeted segments: physical actions on
    the coordinator's current best route ahead (the longest ``n_targets`` segments within the
    look-ahead window), misinformation on its alternatives (the segments whose ACTUAL condition
    is worst – a lie there can lure the coordinator), or ``no_disruption``.

Terminal states
    destination reached · no feasible route (MAX has no legal move) · MAX-turn limit.
    The search depth limit (horizon) is applied by the search algorithms.

Evaluation (identical for Minimax, Alpha-Beta and MCTS)
    U(s) = −( reported cost already driven + cheapest REPORTED cost-to-go from s )
    (−infeasible_penalty if the destination is unreachable).  Searches are run on
    ``coordinator_view(state)`` – a copy whose ACTUAL layer is replaced by the REPORTED one – so
    the coordinator never uses information it does not have.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from app.disruption.actions import (
    BLOCK, FALSE_SAFETY, MISINFORMATION, NOOP, ORDER, OVER, UNDER, WATER_DOWN, DisruptionParams,
    apply_disruption, is_applicable,
)
from app.disruption.scenarios import Scenario
from app.graph.game_graph import GameGraph
from app.graph.objective import Weights, edge_cost
from app.graph.paths import astar, follow, reverse_to
from app.graph.road_state import BaseConditions, Cond

MAX, MIN = "MAX", "MIN"
INF = math.inf


@dataclass(frozen=True)
class GameConfig:
    max_branch: int = 3  # MAX options per decision
    leg_m: float = 600.0  # distance driven per MAX move
    n_targets: int = 2  # segments per disruption kind offered to MIN
    window_legs: float = 2.0  # MIN look-ahead window = window_legs · leg_m
    disruption_budget: int = 4  # non-trivial MIN actions per game
    max_turns: int = 60  # MAX moves before the game is stopped
    lie_stretch_m: float = 1000.0  # extent of one false report along a road
    allow_u_turn: bool = False
    infeasible_penalty: float = 1000.0

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass(frozen=True)
class MaxAction:
    kind: str
    first_edge: int
    leg_edges: tuple[int, ...]
    leg_nodes: tuple[int, ...]
    route_edges: tuple[int, ...]  # full planned route (first edge → destination)
    route_nodes: tuple[int, ...]
    est_cost: float  # REPORTED cost of the planned route from the current position
    player: str = MAX

    @property
    def key(self) -> str:
        return f"MAX:{self.kind}:e{self.first_edge}"


@dataclass(frozen=True)
class MinAction:
    kind: str
    edges: tuple[int, ...] = ()  # one segment (physical) or a road stretch (misinformation)
    variant: str = ""  # misinformation direction: "under" (alternatives) | "over" (plan)
    player: str = MIN

    @property
    def edge(self) -> int | None:
        return self.edges[0] if self.edges else None

    @property
    def key(self) -> str:
        if not self.edges:
            return f"MIN:{self.kind}"
        more = f"+{len(self.edges) - 1}" if len(self.edges) > 1 else ""
        var = f"({self.variant})" if self.variant else ""
        return f"MIN:{self.kind}{var}:e{self.edges[0]}{more}"


Action = MaxAction | MinAction


@dataclass(eq=False)
class GameState:
    pos: int
    prev: int
    source: int
    target: int
    player: str
    ply: int
    turn: int
    path_edges: tuple[int, ...]
    path_nodes: tuple[int, ...]
    trav_rep: float
    trav_act: float
    act: dict[int, Cond]
    rep: dict[int, Cond]
    plan: tuple[int, ...]
    budget: int
    blocks: int
    last: str | None = None
    _rep_key: frozenset | None = field(default=None, repr=False)
    _rep_cost: dict[int, float] | None = field(default=None, repr=False)

    @property
    def rep_key(self) -> frozenset:
        if self._rep_key is None:
            self._rep_key = frozenset(self.rep.items())
        return self._rep_key


@dataclass
class Option:
    first_edge: int
    head: int
    est_cost: float
    route_edges: tuple[int, ...]
    route_nodes: tuple[int, ...]


@dataclass
class Analysis:
    h: float  # cheapest REPORTED cost-to-go from the position
    options: list[Option]


class AdversarialGame:
    def __init__(self, gg: GameGraph, base: BaseConditions, weights: Weights, scenario: Scenario,
                 cfg: GameConfig = GameConfig(), dparams: DisruptionParams = DisruptionParams(),
                 source: int | None = None, target: int | None = None):
        self.gg, self.base, self.W, self.scenario, self.cfg, self.dp = (
            gg, base, weights, scenario, cfg, dparams)
        self.source = gg.source if source is None else source
        self.target = gg.target if target is None else target
        if self.source == self.target:
            raise ValueError("source and destination must differ")
        self.base_cost = [edge_cost(gg.elen[e], gg.espeed[e], base.cond(e), weights)
                          for e in range(gg.n_edges)]
        self.lb = weights.lb_per_m()
        self._cost_cache: dict[tuple[int, Cond], float] = {}
        self._analysis: dict[tuple[int, frozenset], Analysis] = {}
        self._shortcuts: dict[tuple[int, frozenset], tuple[int, ...]] = {}
        self._detours: dict[tuple[int, frozenset], tuple[int, ...]] = {}
        self.analyses = 0  # number of graph searches actually run (cache misses)
        self.analysis_hits = 0

    def clear_cache(self) -> None:
        """Forget cached graph searches (used so every algorithm in a comparison starts cold)."""
        self._analysis.clear()
        self._shortcuts.clear()
        self._detours.clear()
        self.analyses = 0
        self.analysis_hits = 0

    # ------------------------------------------------------------------ costs & layers
    def cost(self, e: int, cond: Cond) -> float:
        k = (e, cond)
        c = self._cost_cache.get(k)
        if c is None:
            c = edge_cost(self.gg.elen[e], self.gg.espeed[e], cond, self.W)
            self._cost_cache[k] = c
        return c

    def cond(self, layer: dict[int, Cond], e: int) -> Cond:
        oc = layer.get(e)
        return oc if oc is not None else self.base.cond(e)

    def layer_cost(self, layer: dict[int, Cond], e: int) -> float:
        oc = layer.get(e)
        return self.base_cost[e] if oc is None else self.cost(e, oc)

    def route_cost(self, layer: dict[int, Cond], edges) -> float:
        return sum(self.layer_cost(layer, e) for e in edges)

    def _rep_costs(self, s: GameState) -> dict[int, float]:
        if s._rep_cost is None:
            s._rep_cost = {e: self.cost(e, c) for e, c in s.rep.items()}
        return s._rep_cost

    # ------------------------------------------------------------------ states
    def initial_state(self) -> GameState:
        return GameState(pos=self.source, prev=-1, source=self.source, target=self.target,
                         player=MAX, ply=0, turn=0, path_edges=(), path_nodes=(self.source,),
                         trav_rep=0.0, trav_act=0.0, act={}, rep={}, plan=(),
                         budget=self.cfg.disruption_budget, blocks=self.scenario.max_blocks)

    @staticmethod
    def coordinator_view(s: GameState) -> GameState:
        """Copy in which ACTUAL := REPORTED – the only information the coordinator has."""
        return GameState(pos=s.pos, prev=s.prev, source=s.source, target=s.target,
                         player=s.player, ply=s.ply, turn=s.turn, path_edges=s.path_edges,
                         path_nodes=s.path_nodes, trav_rep=s.trav_rep, trav_act=s.trav_rep,
                         act=s.rep, rep=s.rep, plan=s.plan, budget=s.budget, blocks=s.blocks,
                         last=s.last)

    # ------------------------------------------------------------------ analysis (cached)
    def analyze(self, s: GameState) -> Analysis:
        key = (s.pos, s.rep_key)
        a = self._analysis.get(key)
        if a is not None:
            self.analysis_hits += 1
            return a
        self.analyses += 1
        if len(self._analysis) > 250_000:
            self._analysis.clear()
        gg = self.gg
        if s.pos == self.target:
            a = Analysis(0.0, [])
        else:
            ov = self._rep_costs(s)
            g, succ = reverse_to(gg, self.target, s.pos, self.base_cost, ov, self.lb)
            opts = []
            for v, e in gg.out_adj[s.pos]:
                c = ov[e] if e in ov else self.base_cost[e]
                gv = g.get(v)
                if c == INF or gv is None or gv == INF:
                    continue
                nodes, edges = follow(succ, v, self.target)
                opts.append(Option(e, v, c + gv, (e, *edges), (s.pos, *nodes)))
            opts.sort(key=lambda o: (o.est_cost, o.first_edge))
            a = Analysis(g.get(s.pos, INF), opts)
        self._analysis[key] = a
        return a

    # ------------------------------------------------------------------ game interface
    def terminal_reason(self, s: GameState) -> str | None:
        if s.pos == self.target:
            return "destination"
        if s.player == MAX:
            if s.turn >= self.cfg.max_turns:
                return "turn_limit"
            if not self.analyze(s).options:
                return "no_route"
        return None

    def is_terminal(self, s: GameState) -> bool:
        return self.terminal_reason(s) is not None

    def legal_actions(self, s: GameState) -> list[Action]:
        return self._max_actions(s) if s.player == MAX else self._min_actions(s)

    def _options(self, s: GameState) -> list[Option]:
        """MAX's candidate options: U-turns excluded unless forced, at most ``max_branch``."""
        opts = self.analyze(s).options
        if not self.cfg.allow_u_turn:
            fwd = [o for o in opts if o.head != s.prev]
            opts = fwd or opts
        return opts[: self.cfg.max_branch]

    def _max_actions(self, s: GameState) -> list[MaxAction]:
        out = []
        for i, o in enumerate(self._options(s)):
            # leg: drive at least leg_m metres (or to the destination) along the option
            acc, k = 0.0, 0
            while k < len(o.route_edges):
                acc += self.gg.elen[o.route_edges[k]]
                k += 1
                if acc >= self.cfg.leg_m:
                    break
            leg_e, leg_n = o.route_edges[:k], o.route_nodes[: k + 1]
            if leg_n[-1] == self.target:
                kind = "reach_destination"
            elif not s.plan:
                kind = "select_route" if i == 0 else "alternative"
            elif o.route_edges == s.plan:
                kind = "continue"  # keep following the current plan
            elif i == 0:
                kind = "reroute"  # the best option now differs from the plan
            else:
                kind = "alternative"
            out.append(MaxAction(kind, o.first_edge, leg_e, leg_n, o.route_edges, o.route_nodes,
                                 o.est_cost))
        return out

    def _window(self, edges: tuple[int, ...], lim: float | None = None) -> list[int]:
        lim = self.cfg.leg_m * self.cfg.window_legs if lim is None else lim
        acc, out = 0.0, []
        for e in edges:
            if acc >= lim:
                break
            out.append(e)
            acc += self.gg.elen[e]
        return out

    def _shortcut(self, s: GameState) -> tuple[int, ...]:
        """Distance-shortest route from the position (known closures excluded), cached."""
        blocked = frozenset(e for e, c in s.rep.items() if c.blocked)
        key = (s.pos, blocked)
        r = self._shortcuts.get(key)
        if r is None:
            ov = {e: INF for e in blocked}
            _, edges = astar(self.gg, s.pos, self.target, self.gg.elen, ov, 0.99)
            r = tuple(edges)
            if len(self._shortcuts) > 100_000:
                self._shortcuts.clear()
            self._shortcuts[key] = r
        return r

    def _detour(self, s: GameState, best: tuple[int, ...]) -> tuple[int, ...]:
        """A materially different second route (penalty method: the best route's segments cost
        x2.5) under the REPORTED state - the realistic alternative corridor. Cached."""
        key = (s.pos, s.rep_key)
        r = self._detours.get(key)
        if r is None:
            ov = dict(self._rep_costs(s))
            for e in best:
                ov[e] = (ov[e] if e in ov else self.base_cost[e]) * 2.5
            _, edges = astar(self.gg, s.pos, self.target, self.base_cost, ov, self.lb)
            r = tuple(edges)
            if len(self._detours) > 100_000:
                self._detours.clear()
            self._detours[key] = r
        return r

    def _score(self, kind: str, a: Cond, e: int) -> float:
        if kind == "false_congestion":
            return a.c * self.gg.elen[e]
        if kind in ("false_waterlogging", WATER_DOWN):
            return a.w * self.gg.elen[e]
        if kind == "false_safety":
            return (100 - a.s) * self.gg.elen[e]
        return self.gg.elen[e]

    def _min_actions(self, s: GameState) -> list[MinAction]:
        """Physical actions target single segments of the coordinator's best route ahead (the
        longest ones in the look-ahead window); misinformation targets a *stretch* of road
        (<= ``lie_stretch_m``) on each alternative route - a false report about a street,
        which can lure the coordinator away from its plan."""
        if s.budget <= 0:
            return [MinAction(NOOP)]
        opts = self._options(s)
        if not opts:
            return [MinAction(NOOP)]
        driven = set(s.path_edges)
        plan = [e for e in self._window(opts[0].route_edges) if e not in driven]
        plan_set = set(plan)
        stretches: list[list[int]] = []
        # the distance-shortest route usually crosses the bad roads the coordinator avoids:
        # misreporting its divergent part is the most effective lure
        short = [e for e in self._shortcut(s) if e not in plan_set and e not in driven]
        if short:
            stretches.append(short)
        best_set = set(opts[0].route_edges)
        detour = self._detour(s, opts[0].route_edges)
        alt_edges: set[int] = set(detour)
        detour_only = [e for e in detour if e not in best_set and e not in driven]
        if detour_only:
            stretches.append(detour_only)
        for o in opts[1:]:
            alt_edges.update(o.route_edges)
            st = [e for e in self._window(o.route_edges) if e not in plan_set and e not in driven]
            if st:
                stretches.append(st)
        # overstating only makes sense on the part of the plan the alternatives do not share
        plan_only = [e for e in opts[0].route_edges if e not in alt_edges and e not in driven]
        if not stretches and plan:
            stretches = [plan]
        n = self.cfg.n_targets
        dp = self.dp
        out: list[MinAction] = []
        for kind in ORDER:
            if kind not in self.scenario.allowed or kind == NOOP:
                continue
            if kind == BLOCK and s.blocks <= 0:
                continue
            if kind in MISINFORMATION:
                # understate on alternatives (lure); overstate on the plan (scare off a good road)
                targets = [(UNDER, st) for st in stretches]
                if kind != FALSE_SAFETY and plan_only:
                    targets.append((OVER, plan_only))
                cands = []
                for variant, st in targets:
                    acc, sel, score = 0.0, [], 0.0
                    for e in st:
                        if acc >= self.cfg.lie_stretch_m:
                            break
                        a = self.cond(s.act, e)
                        if is_applicable(kind, a, self.cond(s.rep, e), dp, variant):
                            sel.append(e)
                            score += self._score(kind, a, e) if variant == UNDER else self.gg.elen[e]
                        acc += self.gg.elen[e]
                    if sel:
                        cands.append((variant == OVER, -score, tuple(sel), variant))
                cands.sort()
                under = [c for c in cands if not c[0]][:n]
                over = [c for c in cands if c[0]][:1]
                out.extend(MinAction(kind, edges, variant) for _, _, edges, variant in under + over)
                continue
            pool = plan + [e for st in stretches for e in st] if kind == WATER_DOWN else plan
            cands1 = []
            for e in dict.fromkeys(pool):
                a = self.cond(s.act, e)
                if is_applicable(kind, a, self.cond(s.rep, e), dp):
                    cands1.append((-self._score(kind, a, e), e))
            cands1.sort()
            out.extend(MinAction(kind, (e,)) for _, e in cands1[:n])
        out.append(MinAction(NOOP))
        return out

    def apply(self, s: GameState, a: Action) -> GameState:
        if isinstance(a, MaxAction):
            return self._apply_max(s, a)
        return self._apply_min(s, a)

    def _apply_max(self, s: GameState, a: MaxAction) -> GameState:
        if s.player != MAX:
            raise ValueError("not MAX's turn")
        act, rep = s.act, s.rep
        rep_new = None
        trav_rep, trav_act = s.trav_rep, s.trav_act
        node, prev = s.pos, s.prev
        p_edges, p_nodes = list(s.path_edges), list(s.path_nodes)
        driven = 0
        for e in a.leg_edges:
            ac = self.cond(act, e)
            rc = self.cond(rep if rep_new is None else rep_new, e)
            if ac.blocked:  # cannot traverse: stop, and the closure becomes known
                if rc != ac:
                    rep_new = dict(rep) if rep_new is None else rep_new
                    rep_new[e] = ac
                break
            trav_rep += self.cost(e, rc)  # what the coordinator believed when it chose the leg
            trav_act += self.cost(e, ac)  # what the vehicle actually experienced
            if rc != ac:  # driving a segment reveals its true condition
                rep_new = dict(rep) if rep_new is None else rep_new
                rep_new[e] = ac
            nxt = self.gg.other_end(e, node)
            prev, node = node, nxt
            p_edges.append(e)
            p_nodes.append(node)
            driven += 1
        plan = a.route_edges[driven:] if driven == len(a.leg_edges) else ()
        return GameState(pos=node, prev=prev, source=s.source, target=s.target, player=MIN,
                         ply=s.ply + 1, turn=s.turn + 1, path_edges=tuple(p_edges),
                         path_nodes=tuple(p_nodes), trav_rep=trav_rep, trav_act=trav_act,
                         act=act, rep=rep if rep_new is None else rep_new, plan=plan,
                         budget=s.budget, blocks=s.blocks, last=a.key)

    def _apply_min(self, s: GameState, a: MinAction) -> GameState:
        if s.player != MIN:
            raise ValueError("not MIN's turn")
        act, rep, budget, blocks = s.act, s.rep, s.budget, s.blocks
        if a.kind != NOOP:
            for e in a.edges:
                ac, rc = self.cond(act, e), self.cond(rep, e)
                na, nr = apply_disruption(a.kind, ac, rc, self.dp, a.variant or UNDER)
                if na != ac:
                    act = dict(act) if act is s.act else act
                    act[e] = na
                if nr != rc:
                    rep = dict(rep) if rep is s.rep else rep
                    rep[e] = nr
            budget -= 1
            if a.kind == BLOCK:
                blocks -= 1
        return GameState(pos=s.pos, prev=s.prev, source=s.source, target=s.target, player=MAX,
                         ply=s.ply + 1, turn=s.turn, path_edges=s.path_edges,
                         path_nodes=s.path_nodes, trav_rep=s.trav_rep, trav_act=s.trav_act,
                         act=act, rep=rep, plan=s.plan, budget=budget, blocks=blocks, last=a.key)

    def evaluate(self, s: GameState) -> float:
        """Coordinator utility estimated from REPORTED information (higher is better for MAX)."""
        if s.pos == self.target:
            return -s.trav_rep
        h = self.analyze(s).h
        if h == INF:
            return -(s.trav_rep + self.cfg.infeasible_penalty)
        return -(s.trav_rep + h)

    def simulate_coordinator(self, s: GameState) -> float:
        """ACTUAL cost of the whole journey if, from ``s`` on, the coordinator always drives its
        best REPORTED option and nobody disrupts any more (re-planning and the reveal of driven
        segments included). Used by the truth-aware Disruption Agent policy."""
        noop = MinAction(NOOP)
        while True:
            if s.player != MAX:
                s = self._apply_min(s, noop)
            reason = self.terminal_reason(s)
            if reason == "destination":
                return s.trav_act
            if reason is not None:
                return s.trav_act + self.cfg.infeasible_penalty
            s = self._apply_max(s, self._max_actions(s)[0])

    def actual_cost_to_go(self, s: GameState, route_edges) -> float:
        """ACTUAL cost of following ``route_edges`` from the current state (inf if blocked)."""
        return self.route_cost(s.act, route_edges)
