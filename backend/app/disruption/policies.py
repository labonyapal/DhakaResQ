"""How the *real* Disruption Agent chooses its move during a simulated episode.

The coordinator's search contains its own model of MIN (worst case on REPORTED information).
The simulated Disruption Agent itself knows the ACTUAL road state and follows a configured
simulation policy:

* ``greedy`` (adversarial) - one-step look-ahead with full knowledge: for every legal action it
  simulates the rest of the coordinator's journey (always the cheapest REPORTED option, with
  re-planning, no further disruptions) and measures it on the ACTUAL state; it picks the action
  that makes the coordinator's actual outcome worst (no action if nothing makes it worse).
  This is what makes misinformation effective: a lie that lures the coordinator onto a truly
  bad road scores highly.
* ``random`` - uniformly random legal action (seeded), as allowed by the assignment.
"""

from __future__ import annotations

import random

from app.search.game import AdversarialGame, GameState, MinAction

POLICIES = ("greedy", "random")


def choose(policy: str, game: AdversarialGame, s: GameState, rng: random.Random) -> tuple[MinAction, list[dict]]:
    actions = game.legal_actions(s)
    if policy == "random":
        return actions[rng.randrange(len(actions))], []
    if policy != "greedy":
        raise ValueError(f"unknown disruption policy {policy!r}")
    scored = []
    for a in actions:
        val = game.simulate_coordinator(game.apply(s, a)) - s.trav_act
        scored.append((val, a))
    best_val = max(v for v, _ in scored)
    noop_val = scored[-1][0]  # "no disruption" is always the last legal action
    if best_val <= noop_val + 1e-9:
        chosen = scored[-1][1]  # nothing hurts the coordinator - do not waste the budget
    else:
        chosen = next(a for v, a in scored if v == best_val)  # first in deterministic order
    table = [{"action": a.key, "predicted_actual_cost_to_go": round(v, 4)} for v, a in scored]
    return chosen, table
