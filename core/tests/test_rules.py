from voltengine.cgm.models import BranchResult, Bus, BusResult, Line, VoltGrid
from voltengine.checks.rules import evaluate_load_flow, evaluate_short_circuit


def test_voltage_bands_and_thermal_loading_severity():
    grid = VoltGrid(id="g", buses=[Bus(id="b1", vn_kv=0.4), Bus(id="b2", vn_kv=0.4)], lines=[Line(id="c", from_bus="b1", to_bus="b2", length_km=0.1, r_ohm_per_km=1, x_ohm_per_km=1, max_i_ka=0.1)])
    results = type("Results", (), {"buses": {"b1": BusResult(vm_pu=0.94, va_degree=0), "b2": BusResult(vm_pu=0.90, va_degree=0)}, "lines": {"c": BranchResult(loading_percent=110, i_ka=0.11, p_from_mw=0, q_from_mvar=0, p_to_mw=0, q_to_mvar=0)}, "transformers": {}})()
    rules = {"load_flow": {"bus_voltage_pu": {"normal_min": 0.95, "normal_max": 1.05, "warning_min": 0.93, "warning_max": 1.07}, "thermal_loading_percent": {"cable_warning": 80, "cable_critical": 100}, "voltage_drop_percent": {"lv_power_feeder_max": 3}}}
    found = evaluate_load_flow(grid, results, rules)
    assert any(v.rule == "load_flow.bus_voltage_pu" and v.element == "b1" and v.severity == "warning" for v in found)
    assert any(v.rule == "load_flow.bus_voltage_pu" and v.element == "b2" and v.severity == "critical" for v in found)
    assert any(v.rule == "load_flow.thermal_loading_percent" and v.severity == "critical" for v in found)
    assert any(v.rule == "load_flow.voltage_drop_percent" for v in found)


def test_missing_rule_sections_are_skipped():
    grid = VoltGrid(id="g", buses=[Bus(id="b", vn_kv=0.4)])
    results = type("Results", (), {"buses": {"b": BusResult(vm_pu=0.8, va_degree=0)}, "lines": {}, "transformers": {}, "short_circuit": {}})()
    assert evaluate_load_flow(grid, results, {}) == []
    assert evaluate_short_circuit(grid, results, {}) == []

