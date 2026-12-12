import pytest


def test_missing_module(monkeypatch):
    import builtins
    real_import = builtins.__import__

    def fake(name, *a, **k):
        if name == "opendssdirect":
            raise ImportError("nope")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake)
    import voltengine.solvers.opendss_lf as opendss_lf
    import importlib
    importlib.reload(opendss_lf)
    with pytest.raises(RuntimeError):
        opendss_lf.run_opendss_load_flow(None)


def test_ieee519():
    from voltengine.solvers.ieee519 import ieee519_compliance

    res = ieee519_compliance(60, 1, {5: 3.0, 7: 2.0})
    assert res["overall_pass"] is True
    bad = ieee519_compliance(60, 1, {5: 11.0})
    assert bad["overall_pass"] is False


def _tiny_grid():
    from voltengine.cgm.models import (
        Bus,
        ExternalGrid,
        Load,
        Transformer2W,
        VoltGrid,
    )

    return VoltGrid(
        id="tiny-dss", name="Tiny DSS", sn_mva=100.0,
        buses=[Bus(id="hv", name="HV", vn_kv=11.0), Bus(id="lv", name="LV", vn_kv=0.4)],
        external_grids=[ExternalGrid(id="ext", name="G", bus="hv", vm_pu=1.0,
                                     s_sc_max_mva=250.0, rx_max=0.1)],
        transformers=[Transformer2W(
            id="tr", name="T", hv_bus="hv", lv_bus="lv", sn_mva=1.0, vn_hv_kv=11.0,
            vn_lv_kv=0.4, vk_percent=5.0, vkr_percent=1.1, vector_group="Dyn11",
            shift_degree=-30.0)],
        loads=[Load(id="ld", name="L", bus="lv", p_mw=0.1, q_mvar=0.03)],
    )


def test_opendss_matches_pandapower_on_dyn_case():
    from voltengine.solvers.opendss_lf import run_opendss_load_flow
    from voltengine.solvers.studies import run_load_flow

    grid = _tiny_grid()
    dss_res = run_opendss_load_flow(grid)
    assert dss_res["converged"]
    pp_res = run_load_flow(grid)
    assert pp_res.converged
    lv = dss_res["bus_voltages"]["lv"]["vm_pu"]
    assert set(lv) == {"A", "B", "C"}
    for ph in ("A", "B", "C"):
        assert abs(lv[ph] - pp_res.buses["lv"].vm_pu) < 0.005, ph
    assert dss_res["element_powers"]["tr"]["p_kw"] == pytest.approx(100.0, abs=2.0)


def test_opendss_factory_converges():
    import json
    from pathlib import Path

    from voltengine.cgm.models import VoltGrid
    from voltengine.solvers.opendss_lf import run_opendss_load_flow

    example = Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json"
    grid = VoltGrid.model_validate(json.loads(example.read_text(encoding="utf-8")))
    res = run_opendss_load_flow(grid)
    assert res["converged"]
    assert res["bus_voltages"]["bus-11kv"]["vm_pu"]["A"] == pytest.approx(1.0, abs=0.01)
    assert "bus-04kv" in res["bus_voltages"]
