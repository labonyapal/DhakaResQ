"""AC-3 arc consistency (Mackworth 1977) over the binary constraints of ``CSPProblem``.

Queue  : all directed arcs (Xi, Xj) for constrained pairs (Xj ∈ neighbors(Xi)).
Revise : remove v ∈ D(Xi) with no w ∈ D(Xj) such that C(Xi=v, Xj=w) holds.
Requeue: when D(Xi) shrinks, every arc (Xk, Xi) with k ≠ j is enqueued again.

Two kinds of wipeout are reported:
  * real-domain wipeout – every resource value of a slot was pruned; only ⊥ remains, so that
    slot provably cannot be served together with the higher-priority demand it competes with;
  * total wipeout       – the domain became empty (possible only in strict mode, i.e. without
    ⊥); the CSP is inconsistent and search is unnecessary.

Global constraints are *not* propagated here: the optional budget is a global sum and is
checked during search and by the validator. No-overlap is decomposed into the binary
constraint above, so AC-3 covers it exactly at the pairwise level (not as a global
all-different, which would be stronger).
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from app.csp.model import CSPProblem, Value

_LOG_CAP = 400


@dataclass
class AC3Result:
    domains: list[list[Value]]
    consistent: bool
    arcs_initial: int = 0
    arcs_processed: int = 0
    revisions: int = 0  # revise() calls that removed ≥1 value
    values_removed: int = 0
    checks: int = 0
    time_ms: float = 0.0
    size_before: list[int] = field(default_factory=list)  # real values per slot
    size_after: list[int] = field(default_factory=list)
    unary_wipeouts: list[dict] = field(default_factory=list)
    wipeouts: list[dict] = field(default_factory=list)
    removal_log: list[dict] = field(default_factory=list)

    def summary(self) -> dict:
        n = len(self.size_before) or 1
        return {
            "consistent": self.consistent,
            "variables": len(self.size_before),
            "arcs_initial": self.arcs_initial,
            "arcs_processed": self.arcs_processed,
            "revisions": self.revisions,
            "values_removed": self.values_removed,
            "constraint_checks": self.checks,
            "time_ms": round(self.time_ms, 3),
            "domain_total_before": sum(self.size_before),
            "domain_total_after": sum(self.size_after),
            "domain_mean_before": round(sum(self.size_before) / n, 3),
            "domain_mean_after": round(sum(self.size_after) / n, 3),
            "unary_wipeouts": len(self.unary_wipeouts),
            "ac3_wipeouts": len(self.wipeouts),
        }


def _disjoint_cover(dom: list[Value]) -> int:
    """Greedy count (capped at 3) of pairwise unit-disjoint real values in a domain."""
    used: set[str] = set()
    n = 0
    for v in dom:
        if v and used.isdisjoint(v):
            used.update(v)
            n += 1
            if n >= 3:
                break
    return n


def ac3(p: CSPProblem, domains: list[list[Value]] | None = None) -> AC3Result:
    t0 = time.perf_counter()
    checks0 = p.checks
    D = [list(d) for d in (domains or p.initial_domains())]
    res = AC3Result(domains=D, consistent=True)
    res.size_before = [sum(1 for v in d if v) for d in D]
    for s in p.slots:
        if not s.domain0:
            res.unary_wipeouts.append({"slot": s.id, "incident": s.incident,
                                       "eliminated": dict(s.eliminated)})
    cover = [_disjoint_cover(d) for d in D]

    queue: deque[tuple[int, int]] = deque()
    in_queue: set[tuple[int, int]] = set()
    for i in range(p.n):
        for j in p.neighbors[i]:
            queue.append((i, j))
            in_queue.add((i, j))
    res.arcs_initial = len(queue)

    while queue:
        i, j = queue.popleft()
        in_queue.discard((i, j))
        res.arcs_processed += 1
        if cover[j] >= 3:
            # Every value has ≤ 2 units, so it can clash with at most 2 of 3 pairwise
            # disjoint values of D(Xj): support is guaranteed without checking.
            continue
        Dj = D[j]
        kept: list[Value] = []
        removed: list[Value] = []
        for v in D[i]:
            if any(p.compatible(i, v, j, w) for w in Dj):
                kept.append(v)
            else:
                removed.append(v)
        if not removed:
            continue
        had_real = any(D[i])
        D[i] = kept
        cover[i] = _disjoint_cover(kept)
        res.revisions += 1
        res.values_removed += len(removed)
        j_has_bottom = any(not w for w in Dj)
        for v in removed:
            if len(res.removal_log) < _LOG_CAP:
                if not v:
                    cname = "priority_precedence"
                elif j_has_bottom:
                    cname = "no_overlap + priority_precedence"
                else:
                    cname = "no_overlap"
                res.removal_log.append({
                    "slot": p.slots[i].id, "value": list(v) if v else "UNASSIGNED",
                    "arc_to": p.slots[j].id, "constraint": cname,
                })
        if not kept:
            res.consistent = False
            res.wipeouts.append({"slot": p.slots[i].id, "incident": p.slots[i].incident,
                                 "kind": "total", "constraint_with": p.slots[j].id})
            break
        if had_real and not any(kept):
            res.wipeouts.append({"slot": p.slots[i].id, "incident": p.slots[i].incident,
                                 "kind": "real", "constraint_with": p.slots[j].id,
                                 "detail": "all resource values pruned; only UNASSIGNED left"})
        for k in p.neighbors[i]:
            if k != j and (k, i) not in in_queue:
                queue.append((k, i))
                in_queue.add((k, i))

    res.size_after = [sum(1 for v in d if v) for d in D]
    res.checks = p.checks - checks0
    res.time_ms = (time.perf_counter() - t0) * 1000
    return res
