import json
from copy import deepcopy
from pathlib import Path

from fastapi.testclient import TestClient

from voltengine.api.app import app


def test_api_endpoints():
    client = TestClient(app)
    grid = json.loads((Path(__file__).parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8"))
    assert client.get("/health").status_code == 200
    assert client.get("/schema/voltgrid").status_code == 200
    names = client.get("/benchmarks").json()
    assert "ieee9" in names
    for name in names:
        assert client.get(f"/benchmarks/{name}").status_code == 200
    assert client.post("/validate", json={"grid": grid}).json()["valid"]
    invalid = client.post("/validate", json={"grid": {"id": "bad"}})
    assert invalid.status_code == 200 and not invalid.json()["valid"]
    assert client.post("/studies/load-flow", json={"grid": grid}).json()["converged"]
    assert client.post("/studies/short-circuit", json={"grid": grid}).json()["converged"]


def test_study_endpoints_use_standards_packs():
    client = TestClient(app)
    grid = json.loads((Path(__file__).parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8"))

    load_flow = client.post(
        "/studies/load-flow", json={"grid": grid, "pack_id": "pack-iec-global"}
    )
    assert load_flow.status_code == 200
    assert load_flow.json()["pack_id"] == "pack-iec-global"
    assert load_flow.json()["pack_version"]

    low_breaker_grid = deepcopy(grid)
    next(item for item in low_breaker_grid["switches"] if item["id"] == "cb-tr1-lv")["rated_breaking_ka"] = 1
    short_circuit = client.post(
        "/studies/short-circuit",
        json={"grid": low_breaker_grid, "pack_id": "pack-iec-global"},
    )
    assert short_circuit.status_code == 200
    assert any(
        violation["rule"] == "short_circuit.breaker_duty"
        and violation["element"] == "cb-tr1-lv"
        and violation["severity"] == "critical"
        for violation in short_circuit.json()["violations"]
    )

    unknown_pack = client.post(
        "/studies/load-flow", json={"grid": grid, "pack_id": "pack-does-not-exist"}
    )
    assert unknown_pack.status_code == 404
    assert "Unknown standards pack" in unknown_pack.json()["detail"]

    packs = client.get("/packs")
    assert packs.status_code == 200
    assert {pack["id"] for pack in packs.json()} == {
        "pack-iec-global", "pack-ansi-us", "pack-bd-bnbc"
    }
    assert all({"id", "version", "name"} <= pack.keys() for pack in packs.json())

