import json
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

