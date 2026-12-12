from pathlib import Path

import pytest

from voltengine.cgm.models import Generator, VoltGrid
from voltengine.checks.model_check import check_model

FACTORY_EXAMPLE = (
    Path(__file__).resolve().parents[2] / "examples" / "factory_substation.volt.json"
)


@pytest.fixture
def factory_grid() -> VoltGrid:
    return VoltGrid.model_validate_json(FACTORY_EXAMPLE.read_text(encoding="utf-8"))


def _copy(grid: VoltGrid) -> VoltGrid:
    """Deep copy a grid through dump/validate, as an editor round-trip would."""
    return VoltGrid.model_validate(grid.model_dump())


def _by_rule(violations, rule):
    return [v for v in violations if v.rule == rule]


def test_healthy_factory_substation_has_no_critical_violations(factory_grid):
    violations = check_model(factory_grid)
    critical = [v for v in violations if v.severity == "critical"]
    for warning in violations:
        print(f"warning: {warning.rule} {warning.element}: {warning.message}")
    assert critical == []
    assert violations == []


def test_island_when_transformer_out_of_service(factory_grid):
    grid = _copy(factory_grid)
    grid.transformers[0].in_service = False
    violations = check_model(grid)
    isolated = _by_rule(violations, "model_check.isolated_bus")
    assert {v.element for v in isolated} == {"bus-04kv", "bus-mcc"}
    assert all(v.severity == "critical" for v in isolated)
    # The external grid is still in service, so the grid has a source.
    assert _by_rule(violations, "model_check.no_source") == []


def test_no_source_when_external_grid_out_of_service(factory_grid):
    grid = _copy(factory_grid)
    grid.external_grids[0].in_service = False
    violations = check_model(grid)
    found = _by_rule(violations, "model_check.no_source")
    assert len(found) == 1
    assert found[0].severity == "critical"
    assert found[0].element == grid.id


def test_tap_pos_out_of_range(factory_grid):
    grid = _copy(factory_grid)
    grid.transformers[0].tap_pos = 99
    found = _by_rule(check_model(grid), "model_check.transformer_tap_range")
    assert len(found) == 1
    assert found[0].element == "tr-1"
    assert found[0].severity == "critical"
    assert found[0].value == 99.0
    assert found[0].limit == 2.0


def test_vk_below_vkr_is_physically_impossible(factory_grid):
    grid = _copy(factory_grid)
    grid.transformers[0].vk_percent = 1.0
    grid.transformers[0].vkr_percent = 2.0
    found = _by_rule(check_model(grid), "model_check.transformer_vk")
    assert len(found) == 1
    assert found[0].element == "tr-1"
    assert found[0].severity == "critical"


def test_zero_length_line(factory_grid):
    grid = _copy(factory_grid)
    # Direct assignment bypasses pydantic validation (validate_assignment is
    # off): length_km is Positive, so model_validate would reject 0. This is
    # the invalid in-memory state check_model exists to catch.
    grid.lines[0].length_km = 0.0
    found = _by_rule(check_model(grid), "model_check.line_length")
    assert len(found) == 1
    assert found[0].element == "cbl-mcc"
    assert found[0].severity == "warning"


def test_dangling_switch_reference(factory_grid):
    grid = _copy(factory_grid)
    # Same bypass as above: the VoltGrid validator would reject a switch
    # pointing at a missing line at load time.
    grid.switches[1].element = "no-such-line"
    found = _by_rule(check_model(grid), "model_check.dangling_switch_ref")
    assert len(found) == 1
    assert found[0].element == "cb-mcc"
    assert found[0].severity == "critical"


def test_hv_bus_voltage_mismatch(factory_grid):
    grid = _copy(factory_grid)
    grid.buses[0].vn_kv = 33.0  # bus-11kv, transformer vn_hv_kv stays 11.0
    found = _by_rule(check_model(grid), "model_check.transformer_voltage_mismatch")
    assert len(found) == 1
    assert found[0].element == "tr-1"
    assert found[0].severity == "warning"
    assert found[0].value > 20.0


def test_line_impedance_warnings(factory_grid):
    grid = _copy(factory_grid)
    grid.lines[0].r_ohm_per_km = 10.0
    grid.lines[0].x_ohm_per_km = 0.1
    found = _by_rule(check_model(grid), "model_check.line_rx_ratio")
    assert len(found) == 1
    assert found[0].severity == "warning"
    assert found[0].value == pytest.approx(100.0)

    grid = _copy(factory_grid)
    grid.lines[0].x_ohm_per_km = 0.0
    found = _by_rule(check_model(grid), "model_check.line_zero_reactance")
    assert len(found) == 1
    assert found[0].severity == "warning"
    assert _by_rule(check_model(grid), "model_check.line_rx_ratio") == []


def test_generator_voltage_mismatch(factory_grid):
    grid = _copy(factory_grid)
    grid.generators.append(
        Generator(id="gen-1", bus="bus-04kv", p_mw=0.5, sn_mva=1.0, vn_kv=11.0)
    )
    found = _by_rule(check_model(grid), "model_check.generator_voltage_mismatch")
    assert len(found) == 1
    assert found[0].element == "gen-1"
    assert found[0].severity == "warning"


def test_external_grid_missing_sc_data(factory_grid):
    grid = _copy(factory_grid)
    grid.external_grids[0].s_sc_max_mva = None
    found = _by_rule(check_model(grid), "model_check.external_grid_sc_data")
    assert len(found) == 1
    assert found[0].element == "grid"
    assert found[0].severity == "warning"
    assert "s_sc_max_mva" in found[0].message


def test_missing_catalog_ref_summary(factory_grid):
    grid = _copy(factory_grid)
    grid.lines[0].catalog_ref = None
    found = _by_rule(check_model(grid), "model_check.missing_catalog_ref")
    # One summary warning per collection type, not per element.
    assert len(found) == 1
    assert found[0].severity == "warning"
    assert found[0].value == 1.0
    assert "lines" in found[0].message


def test_dangling_bus_warns(factory_grid):
    from voltengine.cgm.models import Bus

    grid = _copy(factory_grid)
    grid.buses.append(Bus(id="bus-dead", vn_kv=0.4))
    found = _by_rule(check_model(grid), "model_check.dangling_bus")
    assert [v.element for v in found] == ["bus-dead"]
    assert found[0].severity == "warning"


def test_open_switch_on_in_service_line_warns(factory_grid):
    from voltengine.cgm.models import Switch

    grid = _copy(factory_grid)
    line = grid.lines[0]
    grid.switches.append(
        Switch(id="sw-open", bus=line.from_bus, element_type="line", element=line.id, closed=False)
    )
    found = _by_rule(check_model(grid), "model_check.open_switch")
    assert [v.element for v in found] == ["sw-open"]
    # Closed switch on the same line does not warn.
    next(s for s in grid.switches if s.id == "sw-open").closed = True
    assert _by_rule(check_model(grid), "model_check.open_switch") == []


def test_islanded_generation_warns(factory_grid):
    grid = _copy(factory_grid)
    grid.transformers[0].in_service = False  # PV island at 0.4 kV buses
    found = _by_rule(check_model(grid), "model_check.islanded_generation")
    assert [v.element for v in found] == ["bus-04kv"]
    assert found[0].severity == "warning"
