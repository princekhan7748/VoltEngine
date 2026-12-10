"""Tests for time-series load flow solver."""

import json
from pathlib import Path

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.studies import run_load_flow
from voltengine.solvers.timeseries import run_time_series


def example_grid():
    return VoltGrid.model_validate(
        json.loads((Path(__file__).parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8"))
    )


def test_timeseries_load_scale_increasing():
    """Loadings should be non-decreasing at tr-1 with increasing load_scale."""
    grid = example_grid()
    snapshots = [
        {"load_scale": 1.0, "label": "base"},
        {"load_scale": 1.5, "label": "peak-1.5x"},
        {"load_scale": 2.5, "label": "peak-2.5x"},
    ]
    result = run_time_series(grid, snapshots)

    tr1_loadings = [s["element_loading"].get("tr-1", 0.0) for s in result["steps"]]
    print(f"TR-1 loadings: {[f'{l:.2f}%' for l in tr1_loadings]}")
    assert tr1_loadings[0] <= tr1_loadings[1] <= tr1_loadings[2], "TR-1 loading should not decrease with higher load_scale"

    assert result["worst_step"] == 2, f"Expected worst_step=2, got {result['worst_step']}"
    assert "tr-1" in result["element_max_loading"]
    print(f"element_max_loading['tr-1'] = {result['element_max_loading']['tr-1']:.2f}%")
    print(f"worst_step = {result['worst_step']}, all_converged = {result['all_converged']}")


def test_timeseries_per_element_load_override():
    """Per-element load_scales override should raise its bus loading vs base step."""
    grid = example_grid()
    snapshots = [
        {"load_scale": 1.0, "label": "base"},
        {"load_scale": 1.0, "load_scales": {"load-main": 3.0}, "label": "load-main-3x"},
    ]
    result = run_time_series(grid, snapshots)

    bus_04kv_vm = [s.get("min_vm_pu", 1.0) for s in result["steps"]]
    bus_04kv_vm_step1 = next((s["min_vm_pu"] for s in result["steps"] if s["label"] == "base"), 1.0)
    bus_04kv_vm_step2 = next((s["min_vm_pu"] for s in result["steps"] if s["label"] == "load-main-3x"), 1.0)

    tr1_loading_step1 = next((s["element_loading"].get("tr-1", 0) for s in result["steps"] if s["label"] == "base"), 0)
    tr1_loading_step2 = next((s["element_loading"].get("tr-1", 0) for s in result["steps"] if s["label"] == "load-main-3x"), 0)

    print(f"Step 1 (base): tr-1 loading={tr1_loading_step1:.2f}%, min_vm={bus_04kv_vm_step1:.4f}")
    print(f"Step 2 (load-main 3x): tr-1 loading={tr1_loading_step2:.2f}%, min_vm={bus_04kv_vm_step2:.4f}")

    assert tr1_loading_step2 > tr1_loading_step1, "TR-1 loading should be higher with load-main 3x override"


def test_timeseries_empty_snapshots_raises():
    """Empty snapshots list should raise ValueError."""
    grid = example_grid()
    try:
        run_time_series(grid, [])
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "snapshots must not be empty" in str(e)
    print("Empty snapshots raises ValueError as expected")


def test_timeseries_generation_scale_effect():
    """generation_scale=0 on pv-1 reduces net load effect (loading < same-load step without PV)."""
    grid = example_grid()

    # Step with load_scale=2.0 and PV at full output
    snapshots_with_pv = [
        {"load_scale": 2.0, "generation_scale": 1.0, "label": "load-2x-pv-full"},
    ]
    # Step with load_scale=2.0 and PV at zero output
    snapshots_no_pv = [
        {"load_scale": 2.0, "generation_scale": 0.0, "label": "load-2x-pv-zero"},
    ]

    result_with_pv = run_time_series(grid, snapshots_with_pv)
    result_no_pv = run_time_series(grid, snapshots_no_pv)

    loading_with_pv = result_with_pv["steps"][0]["element_loading"].get("tr-1", 0.0)
    loading_no_pv = result_no_pv["steps"][0]["element_loading"].get("tr-1", 0.0)

    print(f"With PV (generation_scale=1.0): tr-1 loading = {loading_with_pv:.2f}%")
    print(f"Without PV (generation_scale=0.0): tr-1 loading = {loading_no_pv:.2f}%")

    assert loading_no_pv > loading_with_pv, "TR-1 loading should be higher when PV is at zero output"


def test_timeseries_too_many_snapshots_raises():
    """More than 10000 snapshots should raise ValueError."""
    grid = example_grid()
    snapshots = [{"load_scale": 1.0} for _ in range(10001)]
    try:
        run_time_series(grid, snapshots)
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "snapshots must not exceed 10000" in str(e)
    print(">10000 snapshots raises ValueError as expected")


def test_timeseries_all_converged_flag():
    """all_converged should be True when all steps converge."""
    grid = example_grid()
    snapshots = [
        {"load_scale": 1.0},
        {"load_scale": 1.2},
        {"load_scale": 1.5},
    ]
    result = run_time_series(grid, snapshots)
    assert result["all_converged"] is True
    print(f"all_converged = {result['all_converged']}")


if __name__ == "__main__":
    test_timeseries_load_scale_increasing()
    test_timeseries_per_element_load_override()
    test_timeseries_empty_snapshots_raises()
    test_timeseries_generation_scale_effect()
    test_timeseries_too_many_snapshots_raises()
    test_timeseries_all_converged_flag()
    print("\nAll time-series tests passed!")
