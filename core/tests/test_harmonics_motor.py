"""Tests for harmonics.py and motor_start.py."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from voltengine.cgm.models import VoltGrid
from voltengine.checks.harmonics import harmonic_scan
from voltengine.checks.motor_start import motor_starting_at_bus, motor_starting_dip
from voltengine.solvers.studies import run_short_circuit

EXAMPLES = Path(__file__).parents[2] / "examples"


def test_harmonics_single_bus_hand_check():
    """Single 11 kV bus, 250 MVA source rx=0.1, 5th harmonic 100 A injection.

    Hand calculation:
    - Source Z1: Ssc=250 MVA, rx=0.1 -> |Z1| = 100/250 = 0.4 pu
      X1 = 0.4/sqrt(1+0.01) = 0.398 pu, R1 = 0.0398 pu
    - At h=5: R5 = R1*sqrt(5) = 0.0398*2.236 = 0.089 pu
      X5 = X1*5 = 1.99 pu
      Zth_5 = 0.089 + j1.99, |Zth_5| = 1.992 pu
    - I_base = 100e6/(sqrt(3)*11e3) = 5248.6 A
    - I_5_pu = 100/5248.6 = 0.01905 pu
    - V_5_pu = |Zth_5| * I_5_pu = 1.992 * 0.01905 = 0.03795 pu
    - V_5_v = 0.03795 * (11000/sqrt(3)) = 241.3 V phase-neutral
    - THD = V_5 / V_fund = 0.03795 = 3.795%
    """
    grid = VoltGrid.model_validate({
        "id": "harm-hand",
        "buses": [{"id": "bus-11kv", "name": "11 kV", "vn_kv": 11.0}],
        "external_grids": [{
            "id": "grid", "name": "Grid", "bus": "bus-11kv", "vm_pu": 1.0,
            "s_sc_max_mva": 250.0, "s_sc_min_mva": 150.0,
            "rx_max": 0.1, "rx_min": 0.1,
        }],
    })
    injections = {"bus-11kv": {5: 100.0}}
    result = harmonic_scan(grid, injections)
    assert result["orders"] == [5]
    bus_res = result["buses"]["bus-11kv"]
    v5 = bus_res["v_harmonics"][5]
    thd = bus_res["thd_voltage_percent"]
    worst = bus_res["worst_order"]

    # Hand-check: V5 approx 241 V, THD approx 3.8%
    assert v5 == pytest.approx(241.3, rel=0.10)  # within 10%
    assert thd == pytest.approx(3.795, rel=0.10)
    assert worst == 5


def test_harmonics_factory_grid():
    """Factory substation: 5th and 7th injection at MCC bus."""
    path = EXAMPLES / "factory_substation.volt.json"
    grid = VoltGrid.model_validate(json.loads(path.read_text(encoding="utf-8")))
    injections = {
        "bus-mcc": {5: 50.0, 7: 30.0},
    }
    result = harmonic_scan(grid, injections)
    assert result["orders"] == [5, 7]
    assert "bus-mcc" in result["buses"]
    assert 5 in result["buses"]["bus-mcc"]["v_harmonics"]
    assert 7 in result["buses"]["bus-mcc"]["v_harmonics"]
    assert result["buses"]["bus-mcc"]["thd_voltage_percent"] > 0.0
    assert result["buses"]["bus-mcc"]["worst_order"] in (5, 7)


def test_harmonics_unknown_bus_raises():
    grid = VoltGrid.model_validate({
        "id": "harm-bad",
        "buses": [{"id": "bus-1", "vn_kv": 11.0}],
        "external_grids": [{"id": "grid", "bus": "bus-1", "s_sc_max_mva": 100, "rx_max": 0.1}],
    })
    with pytest.raises(ValueError, match="not found in grid"):
        harmonic_scan(grid, {"bus-unknown": {5: 10.0}})


def test_harmonics_bad_order_raises():
    grid = VoltGrid.model_validate({
        "id": "harm-bad",
        "buses": [{"id": "bus-1", "vn_kv": 11.0}],
        "external_grids": [{"id": "grid", "bus": "bus-1", "s_sc_max_mva": 100, "rx_max": 0.1}],
    })
    with pytest.raises(ValueError, match="Harmonic order must be int >= 2"):
        harmonic_scan(grid, {"bus-1": {1: 10.0}})
    with pytest.raises(ValueError, match="Harmonic order must be int >= 2"):
        harmonic_scan(grid, {"bus-1": {2.5: 10.0}})


def test_motor_start_hand_calculation():
    """Ik=20 kA @ 0.4 kV, motor 100 kVA, mult=6, pf=0.3, X/R=7.

    Hand calculation (independent re-computation):
    - Sk = sqrt(3)*0.4*20 = 13.856 MVA
    - Zth = 0.4^2/13.856 = 0.011547 ohm, angle = atan(7) = 81.87 deg
      Rth = 0.001633, Xth = 0.011431
    - I_rated = 100/(sqrt(3)*0.4) = 144.34 A
    - I_start = 6 * 144.34 = 866.0 A
    - Zm = 0.4e3/(sqrt(3)*866) = 0.26667 ohm, angle = acos(0.3) = 72.54 deg
      Rm = 0.08, Xm = 0.25436
    - V_pu = |Zm/(Zth+Zm)| = 0.26667/0.27803 = 0.9591
    - dip = (1-0.9591)*100 = 4.09%
    """
    res = motor_starting_dip(
        grid_or_none=None,
        ik_ka_at_bus=20.0,
        vn_kv=0.4,
        motor_kva=100.0,
        start_multiple=6.0,
        start_pf=0.3,
        source_xr=7.0,
    )
    assert res["voltage_during_start_pu"] == pytest.approx(0.9591, abs=1e-4)
    assert res["dip_percent"] == pytest.approx(4.09, abs=0.01)
    assert res["motor_start_current_a"] == pytest.approx(866.025, rel=1e-3)
    assert res["source_sk_mva"] == pytest.approx(13.856, rel=1e-3)


def test_motor_start_monotonic_dip():
    """Bigger motor -> deeper dip (monotonic)."""
    res1 = motor_starting_dip(None, 20.0, 0.4, 100.0, start_multiple=6.0, start_pf=0.3, source_xr=7.0)
    res2 = motor_starting_dip(None, 20.0, 0.4, 200.0, start_multiple=6.0, start_pf=0.3, source_xr=7.0)
    assert res2["dip_percent"] > res1["dip_percent"]
    assert res2["voltage_during_start_pu"] < res1["voltage_during_start_pu"]


def test_motor_start_factory_wrapper():
    """Wrapper on factory SC result at bus-04kv."""
    path = EXAMPLES / "factory_substation.volt.json"
    grid = VoltGrid.model_validate(json.loads(path.read_text(encoding="utf-8")))
    sc = run_short_circuit(grid)
    assert sc.converged, sc.messages
    assert "bus-04kv" in sc.short_circuit

    res = motor_starting_at_bus(grid, sc, "bus-04kv", motor_kva=150.0, start_multiple=6.0, start_pf=0.25)
    assert "voltage_during_start_pu" in res
    assert "dip_percent" in res
    assert res["dip_percent"] > 0.0
    assert res["voltage_during_start_pu"] < 1.0


def test_motor_start_at_bus_errors():
    path = EXAMPLES / "factory_substation.volt.json"
    grid = VoltGrid.model_validate(json.loads(path.read_text(encoding="utf-8")))
    sc = run_short_circuit(grid)
    assert sc.converged, sc.messages

    with pytest.raises(ValueError, match="not found in grid"):
        motor_starting_at_bus(grid, sc, "bus-nonexistent", 100.0)

    # Bus in grid but no SC duty (grid with two buses, SC only on one)
    grid2 = VoltGrid.model_validate({
        "id": "g2",
        "buses": [
            {"id": "b1", "vn_kv": 0.4},
            {"id": "b2", "vn_kv": 0.4},
        ],
        "external_grids": [{"id": "g", "bus": "b1", "s_sc_max_mva": 100, "rx_max": 0.1}],
    })
    sc2 = run_short_circuit(grid2)
    assert sc2.converged, sc2.messages
    # b2 has no SC duty
    with pytest.raises(ValueError, match="no valid ikss_ka"):
        motor_starting_at_bus(grid2, sc2, "b2", 100.0)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
