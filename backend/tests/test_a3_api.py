"""Assignment 3 API + separation from Assignment 2.

This module is collected before the other Assignment 3 tests, so the first test can check
that nothing of Assignment 3 has been loaded by merely starting the application.
"""

from sqlalchemy import inspect

from app.database import session as dbs


def test_assignment3_is_inactive_until_requested(client):
    from app.graph import game_graph as ggm
    assert ggm.loaded_graph_names() == [], "starting the app must not load Assignment 3"
    assert "a3_runs" not in inspect(dbs.engine).get_table_names()
    assert client.get("/api/health").json()["status"] == "ok"  # Assignment 2 is up
    st = client.get("/api/a3/status").json()
    assert st["optional_mode"] and st["loaded_graphs"] == []


def _a2_fingerprint(client, sid):
    run = client.post(f"/api/scenarios/{sid}/solve", json={"algorithm": "backtracking", "seed": 7}).json()
    assignments = sorted((a["slot_id"], tuple(a["units"]), a["travel_minutes"], a["cost"])
                         for a in run["assignments"])
    return assignments, run["metrics"], run["feasible"]


def test_assignment2_results_do_not_change_when_assignment3_runs(client):
    sc = client.post("/api/scenarios/generate",
                     json={"scale": "small", "seed": 21, "supply_level": "normal",
                           "road_level": "light"}).json()
    before = _a2_fingerprint(client, sc["id"])
    ep = client.post("/api/a3/episodes", json={"graph": "bench-500", "scenario": "combined",
                                                "algorithm": "mcts", "rollouts": 40, "depth": 3})
    assert ep.status_code == 200, ep.text
    after = _a2_fingerprint(client, sc["id"])
    assert before == after
    # Assignment 2 run history does not contain Assignment 3 runs and vice versa
    a2_runs = client.get("/api/runs", params={"scenario_id": sc["id"]}).json()
    assert all(r["algorithm"] in ("backtracking", "cbj", "min_conflicts") for r in a2_runs)
    a3_runs = client.get("/api/a3/runs").json()
    assert all(r["algorithm"] in ("minimax", "alphabeta", "mcts") or "," in r["algorithm"]
               for r in a3_runs)


def test_meta_lists_full_network_and_subsets(client):
    m = client.get("/api/a3/meta").json()
    full = next(g for g in m["graphs"] if g["name"] == "full")
    assert full["nodes"] >= 45_000 and full["is_full_network"]
    assert {s["letter"] for s in m["scenarios"]} == set("ABCDEFGHI")
    assert "SIMULATED" in m["data_notice"]


def test_episode_endpoint_and_stored_live_run(client):
    r = client.post("/api/a3/episodes", json={"graph": "bench-1000", "scenario": "false_safety",
                                               "algorithm": "alphabeta", "depth": 3, "seed": 2})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["result_source"] == "live" and out["turns"][0]["player"] == "MAX"
    assert out["final_route"]["actual_cost"] is not None and "comparison" in out
    stored = client.get(f"/api/a3/runs/{out['run_id']}").json()
    assert stored["source"] == "live" and stored["kind"] == "episode"


def test_decision_endpoint_compares_on_the_same_tree(client):
    r = client.post("/api/a3/decisions", json={"graph": "bench-500", "scenario": "combined",
                                                "depth": 4, "mcts_budgets": [20, 40],
                                                "mcts_seeds": [1, 2]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["checks"]["same_value"] and out["checks"]["same_action"]
    ab = out["results"]["alphabeta"]["stats"]
    assert ab["pruned_branches"] >= 0 and ab["pruning_pct"] is not None
    assert [s["budget"] for s in out["mcts_summary"]] == [20, 40]
    assert len(out["mcts"]) == 4 and all(m["stats"]["rollouts"] == m["budget"] for m in out["mcts"])


def test_validation_errors(client):
    assert client.post("/api/a3/episodes", json={"scenario": "nope"}).status_code == 422
    assert client.post("/api/a3/episodes", json={"graph": "bench-7"}).status_code == 404
    assert client.post("/api/a3/decisions", json={"depth": 0}).status_code == 422
    snap = client.post("/api/a3/snap", json={"graph": "bench-200", "lat": 23.748, "lon": 90.393})
    assert snap.status_code == 200 and snap.json()["node"] >= 0


def test_benchmarks_endpoint_is_marked_precomputed(client):
    r = client.get("/api/a3/benchmarks")
    assert r.status_code in (200, 404)
    if r.status_code == 200:
        assert r.json()["result_source"] == "precomputed"
