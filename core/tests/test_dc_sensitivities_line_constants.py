"""D1 DC load flow, D5 sensitivities, D7 line constants."""

import math

import pytest
from fastapi.testclient import TestClient

from voltengine.api.app import app
from voltengine.cgm.models import VoltGrid
from voltengine.solvers.dc_load_flow import run_dc_load_flow
from voltengine.solvers.line_constants import CableRequest, OverheadRequest, line_constants
from voltengine.solvers.sensitivities import flow_sensitivities, voltage_sensitivities

client = TestClient(app)


def _two_bus(load_mw=0.1):
    return VoltGrid.model_validate(
        {
            "id": "dc2",
            "sn_mva": 1.0,
            "buses": [
                {"id": "B1", "vn_kv": 11.0},
                {"id": "B2", "vn_kv": 11.0},
            ],
            "external_grids": [{"id": "EG", "bus": "B1", "vm_pu": 1.0, "s_sc_max_mva": 100, "rx_max": 0.1}],
            "lines": [
                {
                    "id": "L12",
                    "from_bus": "B1",
                    "to_bus": "B2",
                    "length_km": 10.0,
                    "r_ohm_per_km": 0.1,
                    "x_ohm_per_km": 0.1,
                    "max_i_ka": 0.5,
                }
            ],
            "loads": [{"id": "LD", "bus": "B2", "p_mw": load_mw, "q_mvar": 0.02}],
        }
    )


def test_dc_two_bus_flow_and_angle():
    result = run_dc_load_flow(_two_bus())
    assert result["converged"] and result["slack_bus"] == "B1"
    assert result["branch_flows"][0]["flow_mw"] == pytest.approx(0.1, abs=1e-9)  # slack -> load
    # x_pu = 1.0 ohm / (11^2/1) ; theta2 = -0.1 * x_pu (rad)
    x_pu = 1.0 / 121.0
    assert result["bus_angles_deg"]["B1"] == pytest.approx(0.0, abs=1e-12)
    assert result["bus_angles_deg"]["B2"] == pytest.approx(math.degrees(-0.1 * x_pu), rel=1e-9)


def test_dc_island_is_singular():
    from voltengine.cgm.models import Bus

    grid = _two_bus()
    grid.buses.append(Bus(id="B3", vn_kv=11.0))
    with pytest.raises(ValueError, match="singular"):
        run_dc_load_flow(grid)


def test_ptdf_matches_two_bus_expectation():
    sens = flow_sensitivities(_two_bus())
    # Injecting 1 pu at B2 (slack B1) moves the full flow onto L12.
    assert sens["ptdf"]["L12"]["B2"] == pytest.approx(-1.0, abs=1e-9)
    assert sens["ptdf"]["L12"]["B1"] == pytest.approx(0.0, abs=1e-9)


def test_voltage_sensitivities_signs():
    sens = voltage_sensitivities(_two_bus())
    assert sens["injection_buses"] == ["B2"]
    assert sens["dv_dq_pu_per_pu"]["B2"]["B2"] > 0  # Q injection raises V
    assert sens["dv_dp_pu_per_pu"]["B2"]["B2"] > 0  # P injection raises V (resistive line)
    assert sens["dv_dq_pu_per_pu"]["B1"]["B2"] == pytest.approx(0.0, abs=1e-6)  # slack V fixed


def test_voltage_sensitivity_cap():
    with pytest.raises(ValueError, match="cap"):
        voltage_sensitivities(_two_bus(), max_injection_buses=0)


def test_line_constants_overhead_hand_values():
    req = OverheadRequest(
        positions=[(-4.0, 11.0), (0.0, 11.0), (4.0, 11.0)],
        conductor_radius_m=0.014,
        resistance_ohm_per_km=0.12,
        temperature_c=50.0,
    )
    out = line_constants(req)
    dm = (4 * 4 * 8) ** (1 / 3)
    ds = 0.014 * math.exp(-0.25)
    expected_x1 = 2 * math.pi * 50 * 2e-7 * math.log(dm / ds) * 1000
    assert out["x1_ohm_per_km"] == pytest.approx(expected_x1, rel=1e-9)
    assert out["r_ohm_per_km"] == pytest.approx(0.12 * (1 + 0.00393 * 30), rel=1e-9)
    assert 5.0 < out["c1_nf_per_km"] < 15.0  # typical overhead order
    assert out["x0_ohm_per_km"] > out["x1_ohm_per_km"]
    assert out["r0_ohm_per_km"] > out["r_ohm_per_km"]


def test_line_constants_cable_hand_values():
    req = CableRequest(
        conductor_area_mm2=240.0,
        insulation_thickness_m=0.0055,
        resistance_ohm_per_km_at_reference=0.0754,
    )
    out = line_constants(req)
    r_c = math.sqrt(240e-6 / math.pi)
    ratio = math.log((r_c + 0.0055) / r_c)
    expected_c = 2 * math.pi * 8.8541878128e-12 * 2.3 / ratio * 1e9 * 1000
    expected_x = 2 * math.pi * 50 * (2e-7 * ratio + 5e-8) * 1000
    assert out["c1_nf_per_km"] == pytest.approx(expected_c, rel=1e-9)
    assert out["x1_ohm_per_km"] == pytest.approx(expected_x, rel=1e-9)
    assert 200 < out["c1_nf_per_km"] < 350
    assert out["r0_ohm_per_km"] is None


def test_dc_and_line_constant_endpoints():
    r = client.post("/studies/dc-load-flow", json={"grid": _two_bus().model_dump(mode="json")})
    assert r.status_code == 200 and r.json()["branch_flows"][0]["flow_mw"] == pytest.approx(0.1, abs=1e-9)
    r = client.post("/studies/sensitivities/flow", json={"grid": _two_bus().model_dump(mode="json")})
    assert r.status_code == 200 and r.json()["ptdf"]["L12"]["B2"] == pytest.approx(-1.0, abs=1e-9)
    r = client.post(
        "/studies/line-constants",
        json={
            "kind": "overhead",
            "positions": [[-4, 11], [0, 11], [4, 11]],
            "conductor_radius_m": 0.014,
            "resistance_ohm_per_km": 0.12,
        },
    )
    assert r.status_code == 200 and r.json()["kind"] == "overhead"
    r = client.post("/studies/line-constants", json={"kind": "overhead", "positions": [[0, 0]]})
    assert r.status_code == 400
