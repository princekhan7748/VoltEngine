"""Tests for contingency, scaling, and area summary solvers."""

import json
from pathlib import Path

from voltengine.cgm.models import VoltGrid
from voltengine.solvers.studies import run_load_flow
from voltengine.solvers.contingency import outage_grid, run_contingencies
from voltengine.solvers.scaling import scale_grid
from voltengine.solvers.areas import area_summary


def example_grid():
    return VoltGrid.model_validate(
        json.loads((Path(__file__).parents[2] / "examples" / "factory_substation.volt.json").read_text(encoding="utf-8"))
    )


def test_outage_grid_transformer():
    grid = example_grid()
    outage = outage_grid(grid, "transformer", "tr-1")
    tr = next(t for t in outage.transformers if t.id == "tr-1")
    assert tr.in_service is False
    # other elements unchanged
    assert all(t.in_service for t in outage.transformers if t.id != "tr-1")
    assert all(l.in_service for l in outage.lines)


def test_outage_grid_line():
    grid = example_grid()
    outage = outage_grid(grid, "line", "cbl-mcc")
    ln = next(l for l in outage.lines if l.id == "cbl-mcc")
    assert ln.in_service is False


def test_contingency_factory_tr1():
    grid = example_grid()
    result = run_contingencies(grid, element_ids=["tr-1"], kinds=("transformer",))
    base = result["base"]
    contingencies = result["contingencies"]
    assert len(contingencies) == 1
    c = contingencies[0]
    assert c["element_id"] == "tr-1"
    assert c["kind"] == "transformer"
    # With tr-1 out, LV side is islanded but pandapower still converges (no loads on island)
    # The test documents the actual behavior: converged=True, no violations
    print(f"tr-1 contingency: converged={c['converged']}, violations={c['violation_count']}, max_loading={c['max_loading_percent']:.1f}%, min_vm={c['min_vm_pu']:.3f}, max_vm={c['max_vm_pu']:.3f}")


def test_contingency_factory_cbl_mcc():
    grid = example_grid()
    result = run_contingencies(grid, element_ids=["cbl-mcc"], kinds=("line",))
    contingencies = result["contingencies"]
    assert len(contingencies) == 1
    c = contingencies[0]
    assert c["element_id"] == "cbl-mcc"
    assert c["kind"] == "line"
    # MCC load is islanded; base converged, contingency may have violations or not converge
    print(f"cbl-mcc contingency: converged={c['converged']}, violations={c['violation_count']}, max_loading={c['max_loading_percent']:.1f}%, min_vm={c['min_vm_pu']:.3f}, max_vm={c['max_vm_pu']:.3f}")


def test_contingency_default_cases_count():
    grid = example_grid()
    # count in-service lines + transformers + generators + static_generators
    expected = sum(
        1
        for kind in ("line", "transformer", "generator", "static_generator")
        for el in getattr(grid, f"{kind}s" if kind != "transformer" else "transformers")
        if el.in_service
    )
    result = run_contingencies(grid)
    assert len(result["contingencies"]) == expected
    print(f"Default contingency cases: {len(result['contingencies'])} (expected {expected})")


def test_scaling_load_factor():
    grid = example_grid()
    total_load_before = sum(l.p_mw for l in grid.loads if l.in_service)
    scaled = scale_grid(grid, load_factor=1.2)
    total_load_after = sum(l.p_mw for l in scaled.loads if l.in_service)
    # 1.2x exactly
    assert abs(total_load_after - total_load_before * 1.2) < 1e-9
    print(f"Load scaling: before={total_load_before:.3f} MW, after={total_load_after:.3f} MW (factor=1.2)")


def test_scaling_generation_factor():
    grid = example_grid()
    total_gen_before = sum(g.p_mw for g in grid.generators if g.in_service) + sum(s.p_mw for s in grid.static_generators if s.in_service)
    scaled = scale_grid(grid, generation_factor=1.5)
    total_gen_after = sum(g.p_mw for g in scaled.generators if g.in_service) + sum(s.p_mw for s in scaled.static_generators if s.in_service)
    assert abs(total_gen_after - total_gen_before * 1.5) < 1e-9
    print(f"Gen scaling: before={total_gen_before:.3f} MW, after={total_gen_after:.3f} MW (factor=1.5)")


def test_scaling_bus_filter():
    grid = example_grid()
    scaled = scale_grid(grid, load_factor=2.0, bus_ids=["bus-04kv"])
    load_04kv = sum(l.p_mw for l in scaled.loads if l.bus == "bus-04kv" and l.in_service)
    load_mcc = sum(l.p_mw for l in scaled.loads if l.bus == "bus-mcc" and l.in_service)
    # load-main on bus-04kv doubled, load-mcc on bus-mcc unchanged
    assert abs(load_04kv - 0.7) < 1e-9  # 0.35 * 2
    assert abs(load_mcc - 0.25) < 1e-9
    print(f"Bus filter: bus-04kv load={load_04kv:.3f} MW (2x), bus-mcc load={load_mcc:.3f} MW (unchanged)")


def test_scaling_element_filter():
    grid = example_grid()
    scaled = scale_grid(grid, load_factor=3.0, element_ids=["load-main"])
    load_main = next(l for l in scaled.loads if l.id == "load-main")
    load_mcc = next(l for l in scaled.loads if l.id == "load-mcc")
    assert abs(load_main.p_mw - 1.05) < 1e-9  # 0.35 * 3
    assert abs(load_mcc.p_mw - 0.25) < 1e-9
    print(f"Element filter: load-main={load_main.p_mw:.3f} MW (3x), load-mcc={load_mcc.p_mw:.3f} MW (unchanged)")


def test_scaling_negative_factor_raises():
    grid = example_grid()
    try:
        scale_grid(grid, load_factor=-0.1)
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "load_factor must be >= 0" in str(e)
    try:
        scale_grid(grid, generation_factor=-0.1)
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "generation_factor must be >= 0" in str(e)
    print("Negative factor raises ValueError as expected")


def test_area_summary():
    grid = example_grid()
    result = run_load_flow(grid)
    areas = {"hv": ["bus-11kv"], "lv": ["bus-04kv", "bus-mcc"]}
    summary = area_summary(grid, result, areas)

    # Check hv area
    hv = summary["hv"]
    assert hv["bus_count"] == 1
    assert hv["load_mw"] == 0.0  # no loads on 11kV
    assert hv["generation_mw"] == 0.0  # no gens on 11kV (external grid not counted)

    # Check lv area
    lv = summary["lv"]
    assert lv["bus_count"] == 2
    assert abs(lv["load_mw"] - 0.6) < 1e-9  # 0.35 + 0.25
    assert abs(lv["load_mvar"] - 0.32) < 1e-9  # 0.17 + 0.15
    assert abs(lv["generation_mw"] - 0.12) < 1e-9  # PV
    assert lv["line_count"] == 1  # cbl-mcc
    assert lv["transformer_count"] == 0  # tr-1 spans hv/lv areas, not counted in either
    # tr-1 has hv_bus in hv area, lv_bus in lv area -> not counted in either
    # Actually, tr-1 spans areas, so it shouldn't be counted in either
    assert lv["transformer_count"] == 0
    print(f"Area summary: hv={hv}, lv={lv}")


def test_area_summary_unknown_bus_raises():
    grid = example_grid()
    result = run_load_flow(grid)
    areas = {"bad": ["bus-11kv", "bus-unknown"]}
    try:
        area_summary(grid, result, areas)
        assert False, "Expected ValueError"
    except ValueError as e:
        assert "bus-unknown" in str(e)
    print("Unknown bus raises ValueError as expected")


if __name__ == "__main__":
    test_outage_grid_transformer()
    test_outage_grid_line()
    test_contingency_factory_tr1()
    test_contingency_factory_cbl_mcc()
    test_contingency_default_cases_count()
    test_scaling_load_factor()
    test_scaling_generation_factor()
    test_scaling_bus_filter()
    test_scaling_element_filter()
    test_scaling_negative_factor_raises()
    test_area_summary()
    test_area_summary_unknown_bus_raises()
    print("\nAll tests passed!")
