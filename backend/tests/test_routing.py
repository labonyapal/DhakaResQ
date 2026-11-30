"""Routing on the real Dhaka OSM graph: closures, slow-downs and alternates."""

import pytest

from app.routing.conditions import RoadConditions
from app.routing.dijkstra import alternate_path, shortest_path, sssp
from app.routing.graph import get_graph
from app.routing.travel import compute_travel_table


@pytest.fixture(scope="module")
def g():
    return get_graph()


def test_network_size_preserved(g):
    assert g.meta["raw_osm_nodes"] >= 45_000
    assert g.n_nodes >= 45_000 and g.main_scc_size > 40_000


def test_closure_forces_detour_and_slower_route(g):
    a, b = g.nearest_node(23.7465, 90.3760), g.nearest_node(23.8103, 90.4125)
    free = shortest_path(g, a, b, RoadConditions().edge_costs(g))
    blocked = RoadConditions(closed_edges=set(free.edges[len(free.edges) // 3: len(free.edges) // 2]))
    detour = shortest_path(g, a, b, blocked.edge_costs(g))
    assert detour is not None
    assert not set(detour.edges) & blocked.closed_edges  # never traverses a closed segment
    assert detour.minutes >= free.minutes


def test_fully_blocked_location_is_unreachable(g):
    target = g.nearest_node(23.78, 90.40)
    cut = {e for _, e in g.in_adj[target]} | {e for _, e in g.out_adj[target]}
    rc = RoadConditions(closed_edges=cut)
    src = g.nearest_node(23.74, 90.37)
    assert shortest_path(g, src, target, rc.edge_costs(g)) is None
    table = compute_travel_table(g, rc, {"B": src}, {target})
    assert table.forward("B", target) is None  # → CSP marks it 'unreachable'


def test_waterlogging_increases_travel_time(g):
    a, b = g.nearest_node(23.75, 90.38), g.nearest_node(23.79, 90.41)
    free = shortest_path(g, a, b, RoadConditions().edge_costs(g))
    slow = RoadConditions(edge_factor={e: 4.0 for e in free.edges})
    assert shortest_path(g, a, b, slow.edge_costs(g)).minutes > free.minutes


def test_alternate_route_differs(g):
    a, b = g.nearest_node(23.7465, 90.3760), g.nearest_node(23.8103, 90.4125)
    costs = RoadConditions().edge_costs(g)
    best = shortest_path(g, a, b, costs)
    alt = alternate_path(g, a, b, costs, best)
    assert alt is not None and alt.edges != best.edges and alt.minutes >= best.minutes - 1e-9


def test_sssp_matches_point_to_point(g):
    costs = RoadConditions().edge_costs(g)
    a, b = g.nearest_node(23.73, 90.41), g.nearest_node(23.86, 90.40)
    dist, _ = sssp(g, a, costs)
    assert abs(dist[b] - shortest_path(g, a, b, costs).minutes) < 1e-6
