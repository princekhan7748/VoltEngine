"""Smoke tests for the Batch 1/2 analysis endpoints."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app

REPO = Path(__file__).resolve().parents[2]
FACTORY = REPO / "examples" / "factory_substation.volt.json"
OVERLOADED = REPO / "examples" / "overloaded_feeder.volt.json"

client = TestClient(app)


def _factory() -> dict:
    return json.loads(FACTORY.read_text(encoding="utf-8"))


def test_model_check_endpoint_healthy():
    r = client.post("/checks/model", json={"grid": _factory()})
    assert r.status_code == 200, r.text
    assert r.json()["violations"] == []


def test_contingency_endpoint_island_flag():
    r = client.post("/studies/contingency", json={
        "grid": _factory(), "pack_id": "pack-iec-global", "element_ids": ["tr-1"],
    })
    assert r.status_code == 200, r.text
    case = r.json()["contingencies"][0]
    assert case["element_id"] == "tr-1"
    assert "bus-04kv" in case["isolated_buses"]


def test_time_series_endpoint():
    r = client.post("/studies/time-series", json={
        "grid": _factory(),
        "snapshots": [{"load_scale": 1.0}, {"load_scale": 2.0}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["worst_step"] == 1
    assert body["element_max_loading"]["tr-1"] > body["steps"][0]["max_loading_percent"] - 1


def test_opf_endpoint():
    r = client.post("/studies/opf", json={"grid": _factory()})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["optimal"] is True
    assert "dispatch_mw" in body


def test_pv_qv_curve_endpoints():
    r = client.post("/studies/pv-curve", json={
        "grid": _factory(), "step": 0.5, "max_factor": 2.0,
    })
    assert r.status_code == 200, r.text
    assert r.json()["points"]

    r = client.post("/studies/qv-curve", json={
        "grid": _factory(), "bus_id": "bus-mcc", "q_mvar_points": [0.0, 0.1],
    })
    assert r.status_code == 200, r.text
    pts = r.json()["points"]
    assert pts[1]["vm_pu"] > pts[0]["vm_pu"]


def test_dynamics_endpoint_no_machines_graceful():
    r = client.post("/studies/dynamics", json={"grid": _factory(), "t_end_s": 0.5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stable"] is False  # factory has no synchronous generators
    assert body["messages"]


def test_harmonics_endpoint():
    r = client.post("/checks/harmonics", json={
        "grid": _factory(),
        "injections": {"bus-mcc": {"5": 50.0, "7": 30.0}},
    })
    assert r.status_code == 200, r.text
    assert r.json()["buses"]["bus-mcc"]["thd_voltage_percent"] > 0


def test_motor_start_and_arc_flash_endpoints():
    r = client.post("/checks/motor-start", json={
        "grid": _factory(), "bus_id": "bus-04kv", "motor_kva": 100.0,
    })
    assert r.status_code == 200, r.text
    assert 0 < r.json()["dip_percent"] < 100

    r = client.post("/checks/arc-flash", json={"grid": _factory()})
    assert r.status_code == 200, r.text
    rows = r.json()["rows"]
    assert any(row["bus_id"] == "bus-04kv" for row in rows)


def test_duty_scale_areas_compare_endpoints():
    r = client.post("/report/duty", json={"grid": _factory()})
    assert r.status_code == 200, r.text
    assert {row["switch_id"] for row in r.json()["rows"]} == {"cb-mcc", "cb-tr1-lv"}

    r = client.post("/grid/scale", json={"grid": _factory(), "load_factor": 2.0})
    assert r.status_code == 200, r.text
    total = sum(load["p_mw"] for load in r.json()["loads"])
    assert total == pytest.approx(1.2, abs=0.01)

    r = client.post("/grid/areas", json={
        "grid": _factory(),
        "areas": {"LV": ["bus-04kv", "bus-mcc"]},
    })
    assert r.status_code == 200, r.text
    assert r.json()["LV"]["load_mw"] == pytest.approx(0.6, abs=0.01)

    overloaded = json.loads(OVERLOADED.read_text(encoding="utf-8"))
    r = client.post("/grid/compare", json={"grid": _factory(), "other_grid": overloaded})
    assert r.status_code == 200, r.text
    assert r.json()["summary"]["total_changed"] >= 2


def test_raw_import_endpoint():
    raw = "\n".join([
        "Test case", "title2", "title3",
        "0", "101,'HV',11.0,1,0,0,1.0,0.0,1.1,0.9,1,1,1", "102,'LV',0.4,2,0,0,1.0,0.0,1.1,0.9,1,1,1", "Q",
        "1", "101,'L1',1,1,1,25.0,8.0,0,0,0,0,1,1.0", "Q",
        "3", "101,'G1',1,0,0.0,0.0,-999,-999,1.0,101,10.0,0.0,0.1,0,0,1.0,1,100.0,0.0,0.0,1.0,1.1,0.9", "Q",
        "5", "101,102,0,'T1',1,1,1,1.0,1.0,1.0,0,0,0,0",
        "101,102,0,'T1',1,1,1,1.0,1.0,1.0,0,0,0,0",
        "0,0,0,'T1',1,1,1,1.0,1.0,1.0,0,0,0,0",
        "0.01,0.05,1.0,0,0,1.0,0,1.0,0,1.0,0,0,0,0", "Q",
        "0",
    ])
    r = client.post("/import/raw", json={"text": raw})
    assert r.status_code == 200, r.text
    grid = r.json()["grid"]
    assert len(grid["buses"]) == 2
    assert grid["transformers"][0]["vk_percent"] == pytest.approx(5.0)


def test_export_xlsx_endpoint():
    r = client.post("/results/export-xlsx", json={"grid": _factory()})
    assert r.status_code == 200, r.text
    assert r.content[:2] == b"PK"  # zip container
    assert "spreadsheetml" in r.headers["content-type"]
