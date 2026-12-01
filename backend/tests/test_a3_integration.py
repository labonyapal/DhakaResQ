"""Assignment 3 - Integrated Emergency Simulation.

Checks that integrated mode reads the REAL Assignment 2 allocation (no manual or generated
source/destination), runs the adversarial game with all three algorithms, re-checks failed
vehicles with Assignment 2's unchanged CSP pipeline, and never writes to Assignment 2 data.
"""

import hashlib

import pytest
from sqlalchemy import text

from app.database import session as dbs

A2_TABLES = ("scenarios", "resources", "incidents", "road_conditions", "experiment_runs",
             "assignments", "event_log", "resource_bases")
FAST = {"depth": 2, "rollouts": 30, "max_branch": 3}


def a2_fingerprint() -> dict[str, str]:
    with dbs.engine.connect() as cn:
        return {t: hashlib.sha1(repr(cn.execute(text(f"SELECT * FROM {t} ORDER BY 1")).fetchall())
                                .encode()).hexdigest() for t in A2_TABLES}


@pytest.fixture(scope="module")
def committed(client):
    """A real Assignment 2 workflow: generate -> solve -> commit (through A2's own API)."""
    sc = client.post("/api/scenarios/generate", json={"scale": "small", "seed": 21,
                                                      "supply_level": "normal",
                                                      "road_level": "light"}).json()
    run = client.post(f"/api/scenarios/{sc['id']}/solve",
                      json={"algorithm": "backtracking", "seed": 7}).json()
    assert client.post(f"/api/runs/{run['id']}/commit").status_code == 200
    return sc, run


def first_vehicle(alloc, code=None):
    e = next(e for e in alloc["emergencies"] if code is None or e["incident"]["code"] == code)
    u = next(u for s in e["slots"] for u in s["units"])
    return e, u


def test_allocations_are_read_from_assignment2(client, committed):
    sc, run = committed
    out = client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations").json()
    assert out["source"]["kind"] == "committed" and out["source"]["run_ids"] == [run["id"]]
    assert out["emergencies"], "the committed allocation must yield emergencies"
    # every unit/incident pair must be exactly what A2 assigned and stored
    a2_rows = {(a["incident"], a["slot_id"]): a["units"] for a in run["assignments"]}
    incidents = {i["code"]: i for i in client.get(f"/api/scenarios/{sc['id']}/incidents").json()}
    bases = {b["id"]: b for b in client.get("/api/bases").json()}
    for e in out["emergencies"]:
        inc = e["incident"]
        assert inc["node"] == incidents[inc["code"]]["node_id"]  # destination = A2 incident vertex
        for s in e["slots"]:
            assert [u["code"] for u in s["units"]] == a2_rows[(inc["code"], s["slot_id"])]
            for u in s["units"]:
                assert u["node"] == bases[u["base_id"]]["node_id"]  # source = A2 base vertex
    # a stored run can be read as well (here: the same, committed run)
    by_run = client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations",
                        params={"run_id": run["id"]}).json()
    assert by_run["source"]["kind"] == "run" and len(by_run["emergencies"]) == len(out["emergencies"])


def test_simulation_uses_a2_endpoints_and_compares_three_algorithms(client, committed):
    sc, _ = committed
    alloc = client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations").json()
    e, u = first_vehicle(alloc)
    before = a2_fingerprint()
    r = client.post("/api/a3/integrated/simulate", json={
        "scenario_id": sc["id"], "incident_code": e["incident"]["code"], "units": [u["code"]],
        "disruption_scenario": "combined", **FAST})
    assert r.status_code == 200, r.text
    out = r.json()
    assert a2_fingerprint() == before, "integrated mode must not write to Assignment 2 tables"
    v = out["vehicles"][0]
    assert v["unit"]["code"] == u["code"] and v["source_node"] == u["node"]
    assert v["target_node"] == e["incident"]["node"]
    assert set(v["algorithms"]) == {"minimax", "alphabeta", "mcts"}
    assert [c["algorithm"] for c in out["comparison"]] == ["minimax", "alphabeta", "mcts"]
    for alg, res in v["algorithms"].items():
        ep = res["episode"]
        assert ep["source"] == u["node"] and ep["target"] == e["incident"]["node"]
        assert ep["turns"][0]["player"] == "MAX", "the vehicle moves before the adversary acts"
        assert res["completion"]["status"] in ("served", "late", "failed")
        assert res["completion"]["a2_planned_arrival_minutes"] == v["a2"]["travel_minutes"]
        assert res["coordinator_decisions"] and res["adversary_decisions"]
    # Minimax and Alpha-Beta see the same game and must take the same decisions
    mm, ab = v["algorithms"]["minimax"], v["algorithms"]["alphabeta"]
    assert [t["action"] for t in mm["episode"]["turns"]] == [t["action"] for t in ab["episode"]["turns"]]
    assert out["comparison"][1]["nodes_visited"] <= out["comparison"][0]["nodes_visited"]
    runs = client.get("/api/a3/runs").json()
    assert runs[0]["id"] == out["run_id"] and runs[0]["kind"] == "integrated"


def test_disruptions_trigger_rerouting(client, committed):
    """INC-0004, seed 1: two road blocks on the rescue team's route; the coordinator reroutes
    around them and still reaches the emergency in time (no reassignment needed)."""
    sc, _ = committed
    alloc = client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations").json()
    e, u = first_vehicle(alloc, "INC-0004")
    out = client.post("/api/a3/integrated/simulate", json={
        "scenario_id": sc["id"], "incident_code": "INC-0004", "units": [u["code"]],
        "algorithms": ["alphabeta"], "disruption_scenario": "combined", "seed": 1, **FAST}).json()
    res = out["vehicles"][0]["algorithms"]["alphabeta"]
    blocks = [d for d in res["disruption_events"] if d["action"] == "block_road"]
    assert len(blocks) >= 2
    assert len(res["rerouting_history"]) >= 2
    first_reroute = res["rerouting_history"][0]
    assert first_reroute["after_disruption"] is not None and first_reroute["route_coords"]
    assert res["completion"]["status"] == "served" and res["reassignment"] is None
    assert res["completion"]["disruption_delay_minutes"] is not None


def test_failed_vehicle_is_reassigned_with_assignment2_csp(client, committed):
    """INC-0007, seed 3 / budget 8: the adversary closes the fire unit's only way in, no route
    remains; Assignment 2's CSP (in memory) then proposes a replacement unit."""
    sc, _ = committed
    alloc = client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations").json()
    e, u = first_vehicle(alloc, "INC-0007")
    a2_runs_before = client.get("/api/runs", params={"scenario_id": sc["id"]}).json()
    before = a2_fingerprint()
    out = client.post("/api/a3/integrated/simulate", json={
        "scenario_id": sc["id"], "incident_code": "INC-0007", "units": [u["code"]],
        "algorithms": ["alphabeta"], "disruption_scenario": "combined", "seed": 3,
        "disruption_budget": 8, **FAST}).json()
    res = out["vehicles"][0]["algorithms"]["alphabeta"]
    assert any(d["action"] == "block_road" for d in res["disruption_events"])
    assert res["completion"]["status"] == "failed" and res["completion"]["needs_reassignment"]
    assert res["completion"]["termination"] == "no_route"
    assert res["completion"]["projected_arrival_minutes"] is None
    ra = res["reassignment"]
    assert ra["evaluated"] and ra["persisted"] is False and ra["committed"] is False
    assert u["code"] in ra["excluded_units"] and ra["learned_closures"] > 0
    assert [s["slot_id"] for s in ra["slots"]] == [out["vehicles"][0]["slot_id"]]
    assert ra["recommendation"] == "reassign" and ra["feasible"]
    assert ra["slots"][0]["units"] and u["code"] not in ra["slots"][0]["units"]
    # nothing about the reassignment reached Assignment 2
    assert a2_fingerprint() == before
    assert client.get("/api/runs", params={"scenario_id": sc["id"]}).json() == a2_runs_before


def test_roads_layer_and_validation(client, committed):
    sc, run = committed
    alloc = client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations").json()
    e, u = first_vehicle(alloc)
    roads = client.post("/api/a3/integrated/roads", json={
        "scenario_id": sc["id"], "incident_code": e["incident"]["code"], "unit": u["code"]}).json()
    assert roads["source"] == u["node"] and roads["target"] == e["incident"]["node"]
    assert roads["edges"] and isinstance(roads["a2_closures"], list)
    # a unit that is not assigned to this emergency is refused (no free choice of endpoints)
    other = next(x for em in alloc["emergencies"] if em["incident"]["code"] != e["incident"]["code"]
                 for s in em["slots"] for x in s["units"] if x["code"] != u["code"])
    assert client.post("/api/a3/integrated/roads", json={
        "scenario_id": sc["id"], "incident_code": e["incident"]["code"],
        "unit": other["code"]}).status_code == 422
    assert client.post("/api/a3/integrated/simulate", json={
        "scenario_id": sc["id"], "incident_code": "INC-9999"}).status_code == 404
    assert client.get(f"/api/a3/integrated/scenarios/{sc['id']}/allocations",
                      params={"run_id": run["id"] + 10_000}).status_code == 404
    srcs = client.get("/api/a3/integrated/sources").json()
    assert any(s["id"] == sc["id"] and run["id"] in s["committed_runs"] for s in srcs)
