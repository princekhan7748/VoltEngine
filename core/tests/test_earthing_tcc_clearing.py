"""A7 earthing screening + A3 TCC-derived clearing times."""

import math

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.checks.earthing import (
    EarthingRequest,
    earthing_screening,
    grid_resistance_ohm,
    rod_resistance_ohm,
)
from voltengine.checks.tcc import clearing_times_from_relays
from voltengine.cgm.models import VoltGrid

client = TestClient(app)


def test_rod_resistance_hand_calc():
    expected = 100 / (2 * math.pi * 3) * (math.log(4 * 3 / 0.008) - 1)
    assert rod_resistance_ohm(100, 3, 0.008) == pytest.approx(expected, rel=1e-12)
    assert 30 < expected < 37


def test_grid_resistance_hand_calc():
    rho, length, area, depth = 100.0, 200.0, 400.0, 0.5
    expected = rho * (
        1 / length + 1 / math.sqrt(20 * area) * (1 + 1 / (1 + depth * math.sqrt(20 / area)))
    )
    assert grid_resistance_ohm(rho, length, area, depth) == pytest.approx(expected, rel=1e-12)


def test_earthing_screening_combines_and_counts_rods():
    req = EarthingRequest(
        soil_resistivity_ohm_m=100.0,
        grid_length_m=200.0,
        grid_area_m2=400.0,
        rod_length_m=3.0,
        rod_radius_m=0.008,
        rod_count=4,
    )
    out = earthing_screening(req)
    expected_combined = 1 / (1 / out["grid_resistance_ohm"] + 1 / out["rods_total_resistance_ohm"])
    assert out["combined_resistance_ohm"] == pytest.approx(expected_combined, rel=1e-12)
    assert out["meets_target"] is False  # ~2 ohm combined vs 1 ohm target
    assert out["rods_needed_for_target_alone"] == math.ceil(out["single_rod_resistance_ohm"] / 1.0)
    assert "SCREENING ONLY" in out["notes"][0]


def test_earthing_endpoint_validation():
    r = client.post(
        "/checks/earthing",
        json={"soil_resistivity_ohm_m": 100, "rod_length_m": 3, "rod_radius_m": 0.008, "rod_count": 2},
    )
    assert r.status_code == 200 and r.json()["single_rod_resistance_ohm"] > 30
    r = client.post("/checks/earthing", json={"soil_resistivity_ohm_m": 100})
    assert r.status_code == 400  # neither grid nor rods


def _grid_with_relay():
    return VoltGrid.model_validate(
        {
            "id": "af1",
            "sn_mva": 1.0,
            "buses": [
                {"id": "B1", "vn_kv": 11.0},
                {"id": "B2", "vn_kv": 0.415},
            ],
            "external_grids": [{"id": "EG", "bus": "B1", "vm_pu": 1.0, "s_sc_max_mva": 250, "rx_max": 0.1}],
            "transformers": [
                {
                    "id": "TR",
                    "hv_bus": "B1",
                    "lv_bus": "B2",
                    "sn_mva": 1.0,
                    "vn_hv_kv": 11.0,
                    "vn_lv_kv": 0.415,
                    "vk_percent": 5.0,
                    "vkr_percent": 1.0,
                }
            ],
            "loads": [{"id": "LD", "bus": "B2", "p_mw": 0.2, "q_mvar": 0.05}],
            "relays": [
                {
                    "id": "R-LV",
                    "bus": "B2",
                    "curve": "iec_standard_inverse",
                    "pickup_a": 2000.0,
                    "tms": 0.5,
                    "ct_primary_a": 2500.0,
                },
                {
                    "id": "R-DEAD",
                    "bus": "B2",
                    "curve": "iec_standard_inverse",
                    "pickup_a": 999999.0,
                    "tms": 0.5,
                },
            ],
        }
    )


def test_clearing_times_from_relays_picks_tripping_relay():
    grid = _grid_with_relay()
    fault_a = 20000.0  # M = 10 for R-LV
    expected_relay_t = 0.5 * 0.14 / (10**0.02 - 1)
    out = clearing_times_from_relays(grid, {"B2": fault_a, "B1": fault_a}, breaker_time_s=0.05)
    assert out["B2"]["relay_id"] == "R-LV"  # dead-pickup relay never trips
    assert out["B2"]["relay_time_s"] == pytest.approx(expected_relay_t, rel=1e-12)
    assert out["B2"]["time_s"] == pytest.approx(expected_relay_t + 0.05, rel=1e-12)
    assert "B1" not in out  # no relay at B1 -> caller falls back to default


def test_arc_flash_endpoint_derives_clearing_from_tcc():
    grid = _grid_with_relay()
    payload = {"grid": grid.model_dump(mode="json"), "edition": "2018", "clearing_from_tcc": True}
    r = client.post("/checks/arc-flash", json=payload)
    assert r.status_code == 200, r.text
    rows = {row["bus_id"]: row for row in r.json()["rows"]}
    assert rows["B2"]["clearing_source"] == "tcc"
    assert rows["B2"]["protecting_relay"] == "R-LV"
    assert rows["B2"]["relay_operating_time_s"] > 0
    assert "clearing_source" not in rows["B1"]
    # Without the flag, no derivation happens.
    r2 = client.post(
        "/checks/arc-flash",
        json={"grid": grid.model_dump(mode="json"), "edition": "2018"},
    )
    assert r2.status_code == 200
    assert all("clearing_source" not in row for row in r2.json()["rows"])
