"""Tests for OPF and curve solvers."""

import json
from pathlib import Path

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.curves import pv_curve, qv_curve
from voltengine.solvers.opf import run_opf


def example_grid():
    return VoltGrid.model_validate(json.loads((Path(__file__).parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8")))


def test_opf_synthetic_dispatch():
    """OPF on a minimal grid with ext_grid (cost 50) + gen-A (cost 10)."""
    grid = VoltGrid.model_validate(
        {
            "id": "opf-test",
            "buses": [
                {"id": "bus-slack", "vn_kv": 11.0},
                {"id": "bus-load", "vn_kv": 11.0},
            ],
            "external_grids": [
                {"id": "grid", "bus": "bus-slack", "vm_pu": 1.0, "s_sc_max_mva": 1000, "s_sc_min_mva": 500}
            ],
            "generators": [
                {
                    "id": "gen-A",
                    "bus": "bus-load",
                    "p_mw": 0.0,
                    "vm_pu": 1.0,
                    "sn_mva": 1.0,
                    "min_q_mvar": -0.5,
                    "max_q_mvar": 0.5,
                }
            ],
            "loads": [
                {"id": "load-1", "bus": "bus-load", "p_mw": 0.5, "q_mvar": 0.1}
            ],
            "lines": [
                {
                    "id": "line-1",
                    "from_bus": "bus-slack",
                    "to_bus": "bus-load",
                    "length_km": 1.0,
                    "r_ohm_per_km": 0.1,
                    "x_ohm_per_km": 0.2,
                    "c_nf_per_km": 0,
                    "max_i_ka": 1.0,
                }
            ],
        }
    )
    result = run_opf(grid)
    print(f"OPF synthetic dispatch: {result['dispatch_mw']}")
    print(f"OPF converged: {result['converged']}, optimal: {result['optimal']}")
    assert result["converged"], result["messages"]
    assert result["optimal"], "OPF should be optimal"
    assert "gen-A" in result["dispatch_mw"]
    assert "grid" in result["dispatch_mw"]
    total_dispatch = sum(result["dispatch_mw"].values())
    assert abs(total_dispatch - 0.5) < 0.02, f"Dispatch {total_dispatch} should match load 0.5"


def test_opf_factory_converges():
    """Factory grid with cheap PV (must-take) should converge and be optimal."""
    grid = example_grid()
    result = run_opf(grid)
    print(f"OPF factory dispatch: {result['dispatch_mw']}")
    print(f"OPF factory converged: {result['converged']}, optimal: {result['optimal']}")
    assert result["converged"], result["messages"]
    assert result["optimal"], "Factory OPF should be optimal"
    assert result["load_flow"] is not None
    assert "grid" in result["dispatch_mw"]
    assert "pv-1" in result["dispatch_mw"]
    pv_dispatch = result["dispatch_mw"]["pv-1"]
    assert abs(pv_dispatch - 0.12) < 0.01, f"PV should stay near 0.12 MW (must-take), got {pv_dispatch}"


def test_pv_curve_factory():
    """PV curve on factory grid: min_vm should drop monotonically with load factor."""
    grid = example_grid()
    result = pv_curve(grid, start=1.0, step=0.2, max_factor=2.0)
    print(f"PV curve points: {result['points']}")
    print(f"PV nose_factor: {result['nose_factor']}")

    converged_points = [p for p in result["points"] if p["converged"]]
    assert len(converged_points) >= 2, "At least two converged points expected"

    min_vms = [p["min_vm_pu"] for p in converged_points]
    for i in range(1, len(min_vms)):
        assert min_vms[i] <= min_vms[i - 1] + 1e-3, "min_vm_pu should not increase with load factor"

    if result["nose_factor"] is not None:
        assert result["nose_factor"] > 1.0, "Nose factor should be > 1"


def test_qv_curve_factory():
    """QV curve at bus-mcc: voltage should rise with capacitive injection."""
    grid = example_grid()
    q_points = [-0.1, 0.0, 0.1, 0.2]
    result = qv_curve(grid, "bus-mcc", q_points)
    print(f"QV curve points: {result['points']}")

    assert result["bus"] == "bus-mcc"
    converged = [p for p in result["points"] if p["converged"]]
    assert len(converged) >= 3, "Most QV points should converge"

    vms = [p["vm_pu"] for p in converged]
    for i in range(1, len(vms)):
        assert vms[i] >= vms[i - 1] - 1e-3, "vm_pu should not decrease with capacitive injection"


if __name__ == "__main__":
    test_opf_synthetic_dispatch()
    test_opf_factory_converges()
    test_pv_curve_factory()
    test_qv_curve_factory()
    print("All tests passed!")
