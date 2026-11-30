"""Construct a ``CSPProblem`` from incidents, units and routing results.

All unary constraints are enforced here (node consistency), with every elimination counted
by reason so unserved slots can be explained:

    type         unit category differs from the slot's required category
    unavailable  unit state is not 'available'
    capability   unit lacks a required capability tag
    capacity     ambulance capacity / rescue team size insufficient (and no joint pair fits)
    unreachable  no route exists under current road conditions (closures/flooding)
    deadline     turnout + travel time exceeds the incident's response window
    domain_cap   value dropped because the domain was capped at ``max_domain`` (farthest first)
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import combinations

from app.csp.model import (
    PRIORITY_ORDER, BuildConfig, CSPProblem, IncidentSpec, Slot, SlotRequirement, Unit, Value,
    ValueInfo,
)

TravelFn = Callable[[str, int], "tuple[float, float] | None"]  # (base, node) → (min, km)
BackFn = Callable[[str, int], "float | None"]  # (base, node) → minutes back to base


def unit_unary_reason(unit: Unit, req: SlotRequirement, inc: IncidentSpec,
                      travel: tuple[float, float] | None, cfg: BuildConfig,
                      for_pair: bool = False) -> str | None:
    """Return the first violated unary constraint for (slot requirement, unit), or None."""
    if unit.rtype != req.rtype:
        return "type"
    if unit.state != "available":
        return "unavailable"
    if not req.capabilities <= unit.capabilities:
        return "capability"
    if req.rtype == "ambulance" and unit.capacity < req.min_capacity:
        return "capacity"
    if req.rtype == "rescue" and req.persons and unit.team_size < req.persons and not for_pair:
        return "capacity"
    if travel is None:
        return "unreachable"
    if cfg.turnout_minutes + travel[0] > inc.window_minutes:
        return "deadline"
    return None


def slot_label(req: SlotRequirement, k_of_type: int) -> str:
    prefix = {"ambulance": "AMB", "fire": "FIRE", "rescue": "RESCUE"}[req.rtype]
    return f"{prefix}{k_of_type}"


def build_problem(incidents: list[IncidentSpec], units: list[Unit], travel: TravelFn,
                  back: BackFn, cfg: BuildConfig | None = None) -> CSPProblem:
    cfg = cfg or BuildConfig()
    unit_map = {u.code: u for u in units}
    inc_map = {inc.code: inc for inc in incidents}

    # ---- variables, ordered by importance (rank) --------------------------------------
    raw: list[tuple[tuple, IncidentSpec, int, SlotRequirement, str]] = []
    for inc in incidents:
        per_type: dict[str, int] = {}
        for k, req in enumerate(inc.slots):
            per_type[req.rtype] = per_type.get(req.rtype, 0) + 1
            key = (PRIORITY_ORDER[inc.priority], inc.t_minutes, inc.code, k)
            raw.append((key, inc, k, req, slot_label(req, per_type[req.rtype])))
    raw.sort(key=lambda t: t[0])

    # Lexicographic weights: one unmet higher-priority slot outweighs all lower ones.
    count = {p: 0 for p in PRIORITY_ORDER}
    for _, inc, _, _, _ in raw:
        count[inc.priority] += 1
    w_less = 1
    w_em = count["less_urgent"] * w_less + 1
    w_super = count["emergency"] * w_em + count["less_urgent"] * w_less + 1
    weight = {"super_emergency": w_super, "emergency": w_em, "less_urgent": w_less}

    slots: list[Slot] = []
    intervals: dict[tuple[str, str], tuple[float, float]] = {}
    for idx, (_, inc, k, req, label) in enumerate(raw):
        slot = Slot(idx=idx, id=f"{inc.code}/{label}", incident=inc.code, k=k, req=req,
                    priority=inc.priority, rank=idx, weight=weight[inc.priority])
        singles: list[tuple[float, Value, ValueInfo]] = []
        pair_pool: list[Unit] = []
        for u in units:
            tr = travel(u.base_id, inc.node)
            reason = unit_unary_reason(u, req, inc, tr, cfg)
            if reason == "capacity" and req.rtype == "rescue" and cfg.joint_rescue \
                    and req.allow_joint:
                reason = unit_unary_reason(u, req, inc, tr, cfg, for_pair=True)
                if reason is None:
                    pair_pool.append(u)  # too small alone, may serve jointly with another team
                    continue
            if reason:
                if reason != "type":
                    slot.eliminated[reason] = slot.eliminated.get(reason, 0) + 1
                continue
            assert tr is not None
            arrive = cfg.turnout_minutes + tr[0]
            info = ValueInfo(arrive, tr[1], u.cost_base + u.cost_per_km * tr[1])
            singles.append((arrive, (u.code,), info))
        pairs: list[tuple[float, Value, ValueInfo]] = []
        for a, b in combinations(pair_pool, 2):
            if a.team_size + b.team_size < req.persons:
                continue
            ta, tb = travel(a.base_id, inc.node), travel(b.base_id, inc.node)
            assert ta is not None and tb is not None
            arrive = cfg.turnout_minutes + max(ta[0], tb[0])
            info = ValueInfo(arrive, ta[1] + tb[1],
                             a.cost_base + b.cost_base + a.cost_per_km * ta[1] + b.cost_per_km * tb[1])
            pairs.append((arrive, tuple(sorted((a.code, b.code))), info))
        if pair_pool and not pairs and not singles:
            slot.eliminated["capacity"] = slot.eliminated.get("capacity", 0) + len(pair_pool)
        values = sorted(singles + pairs, key=lambda t: (t[0], len(t[1]), t[1]))
        if len(values) > cfg.max_domain:
            slot.eliminated["domain_cap"] = len(values) - cfg.max_domain
            values = values[: cfg.max_domain]
        slot.domain0 = [v for _, v, _ in values]
        slot.info = {v: info for _, v, info in values}
        slot.units0 = frozenset(r for v in slot.domain0 for r in v)
        for r in slot.units0:
            if (r, inc.code) not in intervals:
                u = unit_map[r]
                go = travel(u.base_id, inc.node)
                assert go is not None
                ret = back(u.base_id, inc.node)
                ret = go[0] if ret is None else ret
                busy = cfg.turnout_minutes + go[0] + inc.service_minutes + ret
                intervals[(r, inc.code)] = (inc.t_minutes, inc.t_minutes + busy)
        slots.append(slot)
    return CSPProblem(slots, inc_map, unit_map, intervals, cfg)
