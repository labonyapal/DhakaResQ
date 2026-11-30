"""Integration tests through the REST API (real OSM graph, SQLite database)."""

import pytest


@pytest.fixture(scope="module")
def scenario(client):
    r = client.post("/api/scenarios/generate",
                    json={"scale": "small", "seed": 3, "supply_level": "normal", "road_level": "light"})
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_network(client):
    h = client.get("/api/health").json()
    assert h["graph_vertices"] >= 45_000
    meta = client.get("/api/network/meta").json()
    assert meta["raw_osm_nodes"] >= 45_000
    roads = client.get("/api/network/roads").json()
    assert roads["type"] == "FeatureCollection" and len(roads["features"]) > 1000


def test_bases_seeded(client):
    bases = client.get("/api/bases").json()
    kinds = {b["kind"] for b in bases}
    assert kinds == {"hospital", "fire_station", "rescue_base"}


def test_generation_is_reproducible(client):
    body = {"scale": "small", "seed": 99, "incident_count": 22}
    a = client.post("/api/scenarios/generate", json=body).json()
    b = client.post("/api/scenarios/generate", json=body).json()
    ia = client.get(f"/api/scenarios/{a['id']}/incidents").json()
    ib = client.get(f"/api/scenarios/{b['id']}/incidents").json()
    strip = lambda xs: [(x["code"], x["category"], x["priority"], x["node_id"], x["reported_minute"]) for x in xs]
    assert strip(ia) == strip(ib) and len(ia) == 22


def test_scale_validation(client):
    r = client.post("/api/scenarios/generate", json={"scale": "small", "incident_count": 90})
    assert r.status_code == 422


def test_incident_crud_and_filter(client, scenario):
    sid = scenario["id"]
    r = client.post(f"/api/scenarios/{sid}/incidents",
                    json={"category": "manhole", "severity": 2, "lat": 23.75, "lon": 90.39})
    assert r.status_code == 201
    inc = r.json()
    assert inc["priority"] == "super_emergency"
    assert any("confined_space" in q.get("capabilities", []) for q in inc["requirements"])
    upd = client.patch(f"/api/incidents/{inc['id']}", json={"notes": "trapped worker"}).json()
    assert upd["notes"] == "trapped worker"
    found = client.get(f"/api/scenarios/{sid}/incidents", params={"category": "manhole"}).json()
    assert any(x["id"] == inc["id"] for x in found)
    closed = client.post(f"/api/incidents/{inc['id']}/close").json()
    assert closed["status"] == "closed"
    assert client.post("/api/scenarios/1/incidents",
                       json={"category": "fire", "lat": 10, "lon": 10}).status_code == 422


def test_candidates_and_route(client, scenario):
    sid = scenario["id"]
    inc = client.get(f"/api/scenarios/{sid}/incidents").json()[0]
    cand = client.get(f"/api/scenarios/{sid}/incidents/{inc['id']}/candidates").json()
    assert cand["slots"] and all("candidates" in s for s in cand["slots"])
    feasible = [c for s in cand["slots"] for c in s["candidates"] if c["feasible"]]
    assert feasible
    unit = feasible[0]["unit"]
    route = client.post(f"/api/scenarios/{sid}/route",
                        json={"unit_code": unit, "incident_code": inc["code"]}).json()
    assert route["reachable"] and route["selected"]["minutes"] > 0 and len(route["selected"]["coords"]) > 1


def test_ac3_solve_validate_commit_reset(client, scenario):
    sid = scenario["id"]
    rep = client.post(f"/api/scenarios/{sid}/ac3").json()
    assert rep["summary"]["consistent"] and len(rep["domains"]) == rep["summary"]["variables"]
    run_ids = []
    for alg in ("backtracking", "cbj", "min_conflicts"):
        run = client.post(f"/api/scenarios/{sid}/solve", json={"algorithm": alg, "seed": 5}).json()
        assert run["feasible"] and run["violations"] == []
        assert len(run["assignments"]) == rep["summary"]["variables"]
        # metrics shown in the UI are exactly the stored experiment record
        stored = client.get(f"/api/runs/{run['id']}").json()
        assert stored["metrics"] == run["metrics"]
        run_ids.append(run["id"])
    c = client.post(f"/api/runs/{run_ids[0]}/commit")
    assert c.status_code == 200, c.text
    assert client.post(f"/api/runs/{run_ids[0]}/commit").status_code == 409  # no double commit
    res = client.get(f"/api/scenarios/{sid}/resources", params={"state": "assigned"}).json()
    assert len(res) == c.json()["units_dispatched"]
    reset = client.post(f"/api/scenarios/{sid}/reset")
    assert reset.status_code == 200
    assert client.get(f"/api/scenarios/{sid}/resources", params={"state": "assigned"}).json() == []


def test_compare_same_inputs(client, scenario):
    sid = scenario["id"]
    out = client.post(f"/api/scenarios/{sid}/compare", json={"seeds": [1, 2]}).json()
    assert set(out["aggregate"]) == {"backtracking", "cbj", "min_conflicts"}
    assert len(out["runs"]) == 6
    variables = {r["params"]["variables"] for r in out["runs"]}
    assert len(variables) == 1  # every algorithm solved the identical problem
    assert all(r["feasible"] for r in out["runs"])


def test_export_and_load_scenario(client, scenario):
    fname = client.post(f"/api/scenarios/{scenario['id']}/export").json()["filename"]
    assert fname in client.get("/api/scenarios/files").json()["files"]
    loaded = client.post("/api/scenarios/load", json={"filename": fname}).json()
    assert loaded["incident_count"] == scenario["incident_count"] or loaded["incident_count"] >= 20
    assert client.post("/api/scenarios/load", json={"filename": "../secret.json"}).status_code == 404
    from app.services.scenario_service import SCENARIO_DIR
    (SCENARIO_DIR / fname).unlink()  # do not leave test artefacts in data/scenarios
