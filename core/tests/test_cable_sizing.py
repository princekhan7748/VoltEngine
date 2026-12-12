"""Automatic cable sizing (A5): ampacity + voltage drop + SC withstand."""

import copy
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.checks.cable_sizing import evaluate_candidate, size_cables

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json"


def _factory() -> VoltGrid:
    return VoltGrid.model_validate(json.loads(EXAMPLE.read_text(encoding="utf-8")))


def _catalog() -> dict:
    def cable(cid: str, size: float, r: float, x: float, amps_ka: float) -> dict:
        return {
            "type": "cable",
            "id": cid,
            "size_mm2": size,
            "conductor": "CU",
            "insulation": "XLPE",
            "rated_kv": 1.0,
            "r_ohm_per_km": r,
            "x_ohm_per_km": x,
            "c_nf_per_km": 300.0,
            "max_i_ka": amps_ka,
        }

    return {
        "cbl-cu-95": cable("cbl-cu-95", 95, 0.193, 0.08, 0.23),
        "cbl-cu-150": cable("cbl-cu-150", 150, 0.124, 0.078, 0.35),
        "cbl-cu-240": cable("cbl-cu-240", 240, 0.0981, 0.08, 0.415),
    }


def _grid_with_cable(ref: str = "cbl-cu-95") -> VoltGrid:
    grid = _factory()
    line = grid.lines[0]
    entry = _catalog()[ref]
    line.catalog_ref = ref
    line.r_ohm_per_km = entry["r_ohm_per_km"]
    line.x_ohm_per_km = entry["x_ohm_per_km"]
    line.max_i_ka = entry["max_i_ka"]
    line.parallel = 2
    return grid


def _row(report: dict, line_id: str = "cbl-mcc") -> dict:
    return next(r for r in report["rows"] if r["line_id"] == line_id)


def test_voltage_drop_hand_calc():
    cand = {"size_mm2": 120.0, "conductor": "CU", "insulation": "XLPE",
            "r_ohm_per_km": 0.2, "x_ohm_per_km": 0.1, "max_i_ka": 10.0}
    result = evaluate_candidate(
        cand, current_a=400.0, cos_phi=0.8, length_km=0.5, vn_kv=11.0,
        parallel=1, fault_current_a=None, max_drop_percent=2.5, clearing_s=1.0,
    )
    expected = math.sqrt(3) * 400 * 0.5 * (0.2 * 0.8 + 0.1 * 0.6) / 11000 * 100
    assert result["drop_percent"] == pytest.approx(expected, rel=1e-3)
    assert result["drop_ok"] is True


def test_ampacity_upsizes_to_next_passing_size():
    grid = _grid_with_cable("cbl-cu-95")
    report = size_cables(
        grid, _catalog(),
        {"cbl-mcc": {"current_a": 800.0, "cos_phi": 0.9}},
        {"bus-04kv": 5000.0},
    )
    row = _row(report)
    # 95 mm2: 2*230 = 460 A < 800 A; 150 mm2: 700 A < 800 A; 240 mm2: 830 A OK.
    assert row["status"] == "undersized"
    assert row["proposed_cable"]["size_mm2"] == 240
    assert any("Ampacity" in r for r in row["reasons"])


def test_sc_withstand_binding():
    grid = _grid_with_cable("cbl-cu-95")
    report = size_cables(
        grid, _catalog(),
        {"cbl-mcc": {"current_a": 100.0, "cos_phi": 0.95}},
        {"bus-04kv": 40000.0},
    )
    row = _row(report)
    # k=143 (Cu/XLPE), t=1 s, parallel=2 -> Smin = 40000/(143*2) = 139.9 mm2.
    assert row["current_checks"]["min_sc_mm2"] == pytest.approx(139.9, rel=1e-2)
    assert row["status"] == "undersized"
    assert row["proposed_cable"]["size_mm2"] == 150
    assert any("SC withstand" in r for r in row["reasons"])


def test_ok_when_current_cable_passes():
    grid = _grid_with_cable("cbl-cu-95")
    report = size_cables(
        grid, _catalog(),
        {"cbl-mcc": {"current_a": 100.0, "cos_phi": 0.95}},
        {"bus-04kv": 5000.0},
    )
    row = _row(report)
    assert row["status"] == "ok"
    assert row["proposed_cable"] is None


def test_no_load_data_row():
    grid = _grid_with_cable()
    report = size_cables(grid, _catalog(), {}, {"bus-04kv": 5000.0})
    assert _row(report)["status"] == "no_load_data"


def test_cable_sizing_endpoint_factory_grid_ok():
    client = TestClient(app)
    grid = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    response = client.post("/checks/cable-sizing", json={"grid": grid})
    assert response.status_code == 200
    body = response.json()
    row = _row(body)
    # Factory feeder: 418 A load on 2 x 415 A catalogue circuits, tiny drop,
    # 240 mm2 >= 94 mm2 SC minimum (27.0 kA / (143 * 2 circuits)) at 1.0 s.
    assert row["status"] == "ok"
    assert row["current_cable"]["size_mm2"] == 240
    assert body["undersized_count"] == 0
