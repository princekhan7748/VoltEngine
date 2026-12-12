import json
from pathlib import Path

from fastapi.testclient import TestClient

from voltengine.api.app import app

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"
client = TestClient(app)


def test_tcc_endpoint_with_internal_short_circuit() -> None:
    payload_grid = json.loads(FACTORY.read_text(encoding="utf-8"))
    payload_grid["relays"] = [
        {"id": "r-mcc", "bus": "bus-mcc", "curve": "iec_very_inverse", "pickup_a": 320.0, "tms": 0.3},
        {"id": "r-lv", "bus": "bus-04kv", "curve": "iec_standard_inverse", "pickup_a": 1600.0, "tms": 0.5},
    ]
    payload_grid["coordination_pairs"] = [
        {"id": "pair-1", "upstream_relay": "r-lv", "downstream_relay": "r-mcc", "required_cti_s": 0.30}
    ]
    response = client.post("/checks/tcc", json={"grid": payload_grid})
    assert response.status_code == 200
    body = response.json()
    assert body["all_pairs_pass"] is True
    assert body["pairs"][0]["margin_s"] >= 0.30
    assert body["curves"]["r-mcc"], "expected plottable curve points"
    lv = next(row for row in body["relays"] if row["id"] == "r-lv")
    # Default CT is 100/5 A, so a 1600 A primary pickup is 80 A secondary.
    assert lv["pickup_secondary_a"] == 80.0
